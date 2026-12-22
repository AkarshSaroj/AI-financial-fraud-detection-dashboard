"""Weekly monitoring after training (days 103-182), and a what-if test of resetting the cut-off every week.

    .venv/bin/python scripts/15_monitoring.py
"""

import json

import numpy as np
import pandas as pd

from _common import OUTPUTS, PROCESSED, load_config
from _methods import MODEL_DIR, model_probability
from _metrics import daily_top
from _policies import MODEL_COST
from _policy import cost_based_actions, genuine_interruption, simulated_cost

OUT = OUTPUTS / "results"
a = load_config()
CUTOFF = json.loads((MODEL_DIR / "policy_cutoffs.json").read_text())[MODEL_COST]
SHARE = a["limits"]["review_capacity_share"]
features = pd.read_csv(MODEL_DIR / "feature_importance.csv")["feature"].head(12).tolist()
features += [c for c in ("amount_log", "relative_hour", "ProductCD", "DeviceType") if c not in features]

data = pd.read_parquet(PROCESSED / "features.parquet")
train = data[data["split"] == "train"]
later = data[data["split"] != "train"].reset_index(drop=True)
later["p"] = model_probability(later)
later["action"] = cost_based_actions(later["p"], later["amount_inr"], later["day"], a, CUTOFF)
later["week"] = (later["day"] - 103) // 7 + 1


def psi(before, now):
    """Population stability index. Below 0.1 small, 0.1-0.25 moderate, above 0.25 large. Missing is its own bucket."""
    if isinstance(before.dtype, pd.CategoricalDtype):
        x, y = before.astype(object).fillna("missing"), now.astype(object).fillna("missing")
    else:
        edges = np.unique(before.dropna().quantile(np.linspace(0, 1, 11)))
        x, y = (pd.Series(np.searchsorted(edges, s, side="right")).where(s.notna().to_numpy(), -1) for s in (before, now))
    q, r = x.value_counts(normalize=True).align(y.value_counts(normalize=True), fill_value=0)
    q, r = q.clip(lower=1e-4), r.clip(lower=1e-4)
    return float(((r - q) * np.log(r / q)).sum())


# 1. Drift ------------------------------------------------------------------------------------------------------------
# Scores on train payments are too confident (the model learned from them), so the score is compared with validation.
reference = later.loc[later["split"] == "validation", "p"]
drift, health = [], []
for week, d in later.groupby("week"):
    drift.append({"week": week, "feature": "model score (vs validation)", "psi": psi(reference, d["p"])})
    drift += [{"week": week, "feature": f, "psi": psi(train[f], d[f])} for f in features]
    y, act = d["isFraud"].to_numpy(), d["action"].to_numpy()
    top = daily_top(d["day"], d["p"], d["amount_inr"], SHARE)
    health.append({
        "week": week, "first_day": d["day"].min(), "last_day": d["day"].max(), "periods": "+".join(d["split"].unique()),
        "payments": len(d),
        # known straight away
        "alert_rate_pct": 100 * np.mean(act > 0), "average_score_pct": 100 * d["p"].mean(),
        # known only after fraud reports arrive (up to 120 days)
        "fraud_rate_pct": 100 * y.mean(), "genuine_interruption_pct": 100 * genuine_interruption(act, y, a),
        "precision_top1_pct": 100 * y[top].mean(), "recall_top1_pct": 100 * y[top].sum() / y.sum()})
drift, health = pd.DataFrame(drift).round(4), pd.DataFrame(health).round(3)
drift.to_csv(OUT / "monitoring_psi.csv", index=False)
health.to_csv(OUT / "monitoring_weekly.csv", index=False)
print(health.to_string(index=False))
print(drift.pivot(index="feature", columns="week", values="psi").round(3).to_string())


# 2. What if the cut-off were reset every week? ----------------------------------------------------------------------------
def expected_interruption(d, cutoff):
    """Interruption estimated from the scores alone: each payment counts as (1 - probability) of a genuine one."""
    act = cost_based_actions(d["p"], d["amount_inr"], d["day"], a, cutoff)
    genuine = 1 - d["p"].to_numpy()
    wrong = a["review"]["genuine_wrongly_blocked_rate"]
    return (genuine[np.isin(act, [1, 2])].sum() + wrong * genuine[act == 3].sum()) / genuine.sum()


def weekly_cutoff(past):
    low, high = 0.0, 1e7
    for _ in range(40):
        middle = (low + high) / 2
        low, high = (middle, high) if expected_interruption(past, middle) > a["limits"]["interruption_target"] else (low, middle)
    return high


test = later[later["split"] == "final_test"].copy()
test["test_week"] = (test["day"] - 153) // 7 + 1
rows, parts = [], []
for week, d in test.groupby("test_week"):
    first = d["day"].min()
    past = later[later["day"].between(first - a["weekly_reset"]["look_back_days"], first - 1)]
    cutoff = weekly_cutoff(past)
    act = cost_based_actions(d["p"], d["amount_inr"], d["day"], a, cutoff)
    parts.append(pd.Series(act, index=d.index))
    for name, x, c in [("fixed cut-off (headline)", d["action"].to_numpy(), CUTOFF), ("reset weekly (what-if)", act, cutoff)]:
        rows.append({"test_week": str(week), "days": f"{first}-{d['day'].max()}", "policy": name, "cutoff_rs": c,
                     "genuine_interruption_pct": 100 * genuine_interruption(x, d["isFraud"], a),
                     "cost_lakh_inr": simulated_cost(x, d["isFraud"], d["amount_inr"], a).sum() / 1e5})
new = pd.concat(parts).reindex(test.index).to_numpy()
for name, x in [("fixed cut-off (headline)", test["action"].to_numpy()), ("reset weekly (what-if)", new)]:
    rows.append({"test_week": "all", "days": "153-182", "policy": name, "cutoff_rs": np.nan,
                 "genuine_interruption_pct": 100 * genuine_interruption(x, test["isFraud"], a),
                 "cost_lakh_inr": simulated_cost(x, test["isFraud"], test["amount_inr"], a).sum() / 1e5})
reset = pd.DataFrame(rows).round(3)
reset.to_csv(OUT / "weekly_reset_what_if.csv", index=False)
print(reset.to_string(index=False))
