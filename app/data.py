"""Data for the app. With the real files in data/processed/ it uses them; without them it makes up a demo sample.
Set DEMO=1 to use the demo sample even when the real files exist."""

import importlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
RESULTS, PROCESSED = ROOT / "outputs" / "results", ROOT / "data" / "processed"

from _common import load_config  # noqa: E402
from _policy import ACTIONS, cost_based_actions, cost_table  # noqa: E402

REAL = os.environ.get("DEMO") != "1" and all((PROCESSED / f).exists() for f in ("scored.parquet", "cases.parquet", "summaries.parquet"))


@st.cache_data
def results(name):
    return pd.read_csv(RESULTS / f"{name}.csv")


@st.cache_data
def payments():
    """Probability, amount, day and label for the validation and final test payments."""
    if REAL:
        return pd.read_parquet(PROCESSED / "scored.parquet",
                               columns=["split", "day", "amount_inr", "model_probability", "isFraud"])
    rng = np.random.default_rng(1)              # SYNTHETIC: random numbers, not taken from the real data
    n = 12000
    p = np.clip(rng.beta(0.25, 6, n), 0.001, 0.99)
    return pd.DataFrame({"split": np.where(np.arange(n) < n // 2, "validation", "final_test"),
                         "day": np.where(np.arange(n) < n // 2, rng.integers(117, 139, n), rng.integers(153, 183, n)),
                         "amount_inr": np.round(rng.lognormal(8.7, 1.0, n)), "model_probability": p,
                         "isFraud": (rng.random(n) < p).astype(int)})


@st.cache_data
def queue():
    """Flagged payments with reasons, fact pack and (for about 100 of them) an AI summary."""
    if REAL:
        cases = pd.read_parquet(PROCESSED / "cases.parquet")
        notes = pd.read_parquet(PROCESSED / "summaries.parquet")[["case_id", "result", "model", "summary"]]
        return cases.merge(notes, on="case_id", how="left")
    a, d = load_config(), payments().query("split == 'final_test'").reset_index(drop=True)
    act = cost_based_actions(d["model_probability"], d["amount_inr"], d["day"], a, 3000)
    d = d.assign(action=np.array(ACTIONS)[act],
                 expected_loss_if_approved=cost_table(d["model_probability"].to_numpy(), d["amount_inr"].to_numpy(), a)[:, 0])
    d = d[d["action"] != "approve"].head(60).reset_index(drop=True)
    d["case_id"] = [f"DEMO{i:03d}" for i in range(1, len(d) + 1)]
    write_note = importlib.import_module("14_ai_summaries").template
    rows = []
    for r in d.itertuples():
        recent = int(r.day) % 5
        reasons = [{"id": "R1", "reason": f"Amount Rs {round(r.amount_inr, -2):,.0f}, compared with this made-up customer's usual spend",
                    "masked": False, "share_of_upward_push_pct": 45},
                   {"id": "R2", "reason": f"Customer (estimated) has {recent} earlier payments in the last 24 hours", "masked": False,
                    "share_of_upward_push_pct": 30}]
        pack = {"case_id": r.case_id, "fraud_probability_pct": round(100 * r.model_probability, 1), "amount_rs": int(round(r.amount_inr, -2)),
                "action": {"otp": "OTP", "block": "block", "review": "manual review"}[r.action], "reasons": reasons,
                "earlier_activity": {"payments_last_24_hours": recent, "payments_last_7_days": recent + 1, "payments_last_30_days": recent + 3}}
        rows.append({"reasons": json.dumps(reasons), "fact_pack": json.dumps(pack), "summary": json.dumps(write_note(pack))})
    return pd.concat([d, pd.DataFrame(rows)], axis=1).assign(result="demo")
