"""Give every flagged final-test payment its reasons, and build fact packs for the AI summaries.

A fact pack holds only derived facts known at payment time. It never holds the true label or a raw Vesta row.

    .venv/bin/python scripts/13_explain_cases.py
"""

import json

import lightgbm as lgb
import numpy as np
import pandas as pd

from _common import OUTPUTS, PROCESSED, load_config
from _methods import MODEL_DIR
from _policy import cost_table
from _reasons import FAMILIES, explain, family_of

a = load_config()
card = json.loads((MODEL_DIR / "model_card.json").read_text())
features, cal = card["features"], card["calibration"]
data = pd.read_parquet(PROCESSED / "features.parquet", filters=[("split", "in", ["train", "final_test"])])
scored = pd.read_parquet(PROCESSED / "scored.parquet").query("split == 'final_test'").set_index("TransactionID")
train = data[data["split"] == "train"]
test = data[data["split"] == "final_test"].set_index("TransactionID")
test = test.join(scored[["model_probability", "action"]])
flagged = test[test["action"] != "approve"].copy()

# SHAP values, and the check that they add up to the model's own output ------------------------------------------
model = lgb.Booster(model_file=(PROCESSED / "lightgbm.txt").as_posix())
contrib = np.asarray(model.predict(flagged[features], pred_contrib=True))       # last column = starting point
raw = model.predict(flagged[features], raw_score=True)
gap = np.abs(contrib.sum(axis=1) - raw).max()
back = 1 / (1 + np.exp(-(cal["slope"] * contrib.sum(axis=1) + cal["intercept"])))
prob_gap = np.abs(back - flagged["model_probability"]).max()
assert gap < 1e-6 and prob_gap < 1e-6, (gap, prob_gap)
print(f"SHAP check on {len(flagged):,} payments: largest gap to model output {gap:.1e}, to probability {prob_gap:.1e}")

numeric = [f for f in features if not isinstance(data[f].dtype, pd.CategoricalDtype)]
train_sorted = {f: np.sort(train[f].dropna().to_numpy()) for f in numeric}
flagged["amount_rounded"] = (flagged["amount_inr"] / 100).round().astype(int) * 100        # nearest Rs 100
cost = cost_table(flagged["model_probability"].to_numpy(), flagged["amount_inr"].to_numpy(), a)
flagged["expected_loss_if_approved"] = cost[:, 0]
flagged["saving_per_genuine"] = (cost[:, 0] - cost[:, 1]) / (1 - flagged["model_probability"])

reasons = []
for i, (_, r) in enumerate(flagged.iterrows()):
    row = {**r.to_dict(), "_amount_sorted": train_sorted["amount_log"]}
    reasons.append(explain(contrib[i, :-1], features, row, train_sorted))
flagged["reasons"] = [json.dumps(r) for r in reasons]


def fact_pack(case_id, r):
    n30 = int(r["cust_count_30d"])
    return {
        "case_id": case_id,
        "fraud_probability_pct": round(100 * r["model_probability"], 1),
        "amount_rs": int(r["amount_rounded"]),
        "action": {"otp": "OTP", "block": "block", "review": "manual review"}[r["action"]],
        "expected_loss_if_approved_rs": int(round(r["expected_loss_if_approved"], -2)),
        "reasons": [{k: x[k] for k in ("id", "reason", "masked", "share_of_upward_push_pct")} for x in json.loads(r["reasons"])],
        "earlier_activity": {
            "customer_id_is_estimated": True,
            "payments_last_24_hours": int(r["cust_count_24h"]), "payments_last_7_days": int(r["cust_count_7d"]),
            "payments_last_30_days": n30,
            "average_amount_last_30_days_rs": int(round(r["cust_amount_mean_30d"] * a["currency"]["usd_inr"], -2)) if n30 else None,
        },
    }


flagged["case_id"] = [f"F{i:04d}" for i in range(1, len(flagged) + 1)]
flagged["fact_pack"] = [json.dumps(fact_pack(r["case_id"], r)) for _, r in flagged.iterrows()]

# Pick the cases for AI summaries by the fixed rule in config/assumptions.yaml -------------------------------------------
rule = a["case_summaries"]
flagged["money_at_risk"] = flagged["model_probability"] * flagged["amount_inr"]
left = flagged
groups = []
for name, pool, column, ascending in [
        ("high value", lambda d: d, "money_at_risk", False),
        ("borderline", lambda d: d[d["action"] == "otp"], "saving_per_genuine", True),
        ("false alarm", lambda d: d[d["isFraud"] == 0], "model_probability", False)]:
    size = rule[{"high value": "high_value", "borderline": "borderline", "false alarm": "false_alarms"}[name]]
    pick = pool(left).sort_values(column, ascending=ascending).head(size).index
    groups.append(pd.Series(name, index=pick))
    left = left.drop(pick)
flagged["summary_group"] = pd.concat(groups).reindex(flagged.index)

keep = ["case_id", "day", "amount_inr", "model_probability", "action", "expected_loss_if_approved", "reasons",
        "fact_pack", "summary_group", "isFraud"]
flagged[keep].reset_index(drop=True).to_parquet(PROCESSED / "cases.parquet", index=False)

# Summary for the repo: which reason families matter for flagged payments ---------------------------------------------------
fam = pd.DataFrame(contrib[:, :-1], columns=features).T.groupby(family_of).sum().T
top = pd.Series([r[0]["family"] for r in reasons]).value_counts()
table = pd.DataFrame({"family": [FAMILIES[f][1] for f in fam.columns], "meaning_masked": [FAMILIES[f][0] for f in fam.columns],
                      "mean_push": fam.mean().to_numpy(),
                      "top_reason_pct": 100 * top.reindex(fam.columns).fillna(0).to_numpy() / len(fam)})
table = table.sort_values("mean_push", ascending=False).round(3)
table.to_csv(OUTPUTS / "results" / "reason_families.csv", index=False)
print(table.to_string(index=False))
print(flagged["summary_group"].value_counts(), "\n", json.dumps(json.loads(flagged[flagged.summary_group == "high value"].iloc[0]["fact_pack"]), indent=1))
