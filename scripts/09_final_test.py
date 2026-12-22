"""Score the final test period ONCE, with everything frozen and committed beforehand.

Refuses to run if the model, cut-offs, config or scripts have uncommitted changes. Saves summary tables to
outputs/results/ and row-level scores (not in git) to data/processed/.

    .venv/bin/python scripts/09_final_test.py
"""

import json
import subprocess

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from _common import OUTPUTS, PROCESSED, ROOT, load_config
from _methods import LIGHTGBM, LOGISTIC, MODEL_DIR, RULES, all_scores, fingerprints
from _metrics import daily_top, evaluate, top_within_interruption
from _policies import MODEL_COST, RULES_COST, apply_policy, probability
from _policy import ACTIONS, genuine_interruption, simulated_cost

changed = subprocess.run(["git", "status", "--porcelain", "outputs/model", "config", "scripts"],
                         cwd=ROOT, capture_output=True, text=True).stdout
assert not changed, "Commit the frozen model, cut-offs and scripts first:\n" + changed
assert fingerprints() == json.loads((MODEL_DIR / "frozen_files.json").read_text()), "A fitted model file has changed"
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()

OUT = OUTPUTS / "results"
OUT.mkdir(parents=True, exist_ok=True)
a = load_config()
SHARE, CAP = a["limits"]["review_capacity_share"], a["limits"]["genuine_interruption_cap"]
RUNS = 500                                            # bootstrap repeats

test = pd.read_parquet(PROCESSED / "features.parquet", filters=[("split", "=", "final_test")]).reset_index(drop=True)
train_ids = set(pd.read_parquet(PROCESSED / "features.parquet", columns=["customer_id"],
                                filters=[("split", "=", "train")])["customer_id"])
test["seen_in_train"] = test["customer_id"].isin(train_ids)
calibrators = joblib.load(PROCESSED / "calibrators.joblib")
cutoffs = json.loads((MODEL_DIR / "policy_cutoffs.json").read_text())
scores = all_scores(test)
y, amount = test["isFraud"].to_numpy(), test["amount_inr"].to_numpy()
prob = {m: probability(m, scores, calibrators) for m in (LIGHTGBM, RULES, LOGISTIC)}

GROUPS = {
    "All payments": np.ones(len(test), bool),
    "Customer seen in train": test["seen_in_train"].to_numpy(),
    "Customer not seen in train": ~test["seen_in_train"].to_numpy(),
    "No earlier fraud on this customer": test["had_fraud_before"].to_numpy() == 0,
    "After an earlier fraud on this customer": test["had_fraud_before"].to_numpy() == 1,
}

# Bootstrap: draw whole customers, not single payments, because labels are linked within a customer. ------------------
rng = np.random.default_rng(42)
codes = test["customer_id"].factorize()[0]
rows_of = pd.Series(np.arange(len(test))).groupby(codes).apply(np.array).tolist()

def draws():
    for _ in range(RUNS):
        yield np.concatenate([rows_of[i] for i in rng.integers(0, len(rows_of), len(rows_of))])


def group_measures(rows, score):
    """Cut-offs are set across ALL payments, then results are read inside each group."""
    s, yy, amt = score[rows], y[rows], amount[rows]
    top = daily_top(test["day"].to_numpy()[rows], s, amt, SHARE)
    over = top_within_interruption(s, amt, yy, CAP)
    result = {}
    for g, mask in GROUPS.items():
        m = mask[rows]
        fraud, value = yy[m], (yy * amt)[m]
        result[g] = {"pr_auc": average_precision_score(fraud, s[m]), "roc_auc": roc_auc_score(fraud, s[m]),
                     "precision_at_capacity": fraud[top[m]].mean(), "recall_at_capacity": fraud[top[m]].sum() / fraud.sum(),
                     "value_caught_at_capacity": value[top[m]].sum() / value.sum(),
                     "recall_at_interruption_cap": fraud[over[m]].sum() / fraud.sum()}
    return pd.DataFrame(result).T.stack()


everything = np.arange(len(test))
point = {m: group_measures(everything, s) for m, s in scores.items()}
samples = {m: [] for m in scores}
actions = {p: apply_policy(p, test, scores, calibrators, a, cutoffs) for p in ["Approve everything", *cutoffs]}
costs = {p: simulated_cost(act, y, amount, a) for p, act in actions.items()}
cost_samples = {p: [] for p in actions}
for i, rows in enumerate(draws()):
    for m, s in scores.items():
        samples[m].append(group_measures(rows, s))
    for p in actions:
        cost_samples[p].append(costs[p][rows].sum())

table = []
for m in scores:
    low, high = pd.concat(samples[m], axis=1).quantile(.025, axis=1), pd.concat(samples[m], axis=1).quantile(.975, axis=1)
    for (g, measure), value in point[m].items():
        table.append((m, g, measure, value, low[g, measure], high[g, measure]))
pd.DataFrame(table, columns=["method", "group", "measure", "value", "low_95", "high_95"]).round(4).to_csv(
    OUT / "test_metrics.csv", index=False)
pd.DataFrame([(g, m.sum(), y[m].sum(), 100 * y[m].mean(), (y * amount)[m].sum() / 1e5) for g, m in GROUPS.items()],
             columns=["group", "transactions", "fraud", "fraud_rate_pct", "fraud_lakh_inr"]).round(2).to_csv(
    OUT / "test_groups.csv", index=False)

# Same alert count, ranked by money at risk (probability x amount) instead of probability
pd.DataFrame({m: evaluate(test, scores[m], SHARE, CAP, p * amount) for m, p in prob.items()}).T.round(4).to_csv(
    OUT / "test_value_ranking.csv", index_label="method")

# Calibration ----------------------------------------------------------------------------------------------------------
p = prob[LIGHTGBM]
bins = pd.cut(p, [0, .005, .01, .02, .05, .1, .2, .4, .6, .8, 1], include_lowest=True)
pd.DataFrame({"p": p, "y": y, "bin": bins}).groupby("bin", observed=True).agg(
    transactions=("y", "size"), predicted=("p", "mean"), actual=("y", "mean")).round(4).to_csv(OUT / "test_calibration.csv")
ratio = lambda name: np.quantile([s["All payments", "pr_auc"] / r["All payments", "pr_auc"]
                                  for s, r in zip(samples[LIGHTGBM], samples[name])], [.025, .975])
saving = lambda base: np.quantile(1 - np.array(cost_samples[MODEL_COST]) / np.array(cost_samples[base]), [.025, .975])
pd.Series({
    "frozen_commit": commit, "expected_fraud": round(p.sum(), 1), "actual_fraud": int(y.sum()),
    "brier": round(brier_score_loss(y, p), 5), "brier_if_always_base_rate": round(y.mean() * (1 - y.mean()), 5),
    "pr_auc_vs_rules_ratio_95": np.round(ratio(RULES), 2).tolist(),
    "saving_vs_rules_cost_based_95": np.round(saving(RULES_COST), 3).tolist(),
    "saving_vs_approve_everything_95": np.round(saving("Approve everything"), 3).tolist(),
}).to_csv(OUT / "test_checks.csv", header=["value"], index_label="check")

# Policies ----------------------------------------------------------------------------------------------------------------
rows = []
for policy, act in actions.items():
    low, high = np.quantile(cost_samples[policy], [.025, .975]) / 1e5
    rows.append({"policy": policy, "cost_lakh_inr": costs[policy].sum() / 1e5, "low_95": low, "high_95": high,
                 "saving_vs_approve_pct": 100 * (1 - costs[policy].sum() / costs["Approve everything"].sum()),
                 "genuine_interruption_pct": 100 * genuine_interruption(act, y, a),
                 "fraud_value_treated_pct": 100 * (y * amount)[act > 0].sum() / (y * amount).sum(),
                 **{f"{n}_count": int((act == i).sum()) for i, n in enumerate(ACTIONS)}})
pd.DataFrame(rows).round(2).to_csv(OUT / "test_policies.csv", index=False)

# Row-level scores for the app and monitoring steps. NOT in git.
val = pd.read_parquet(PROCESSED / "features.parquet", filters=[("split", "=", "validation")]).reset_index(drop=True)
val_scores = all_scores(val)
val["seen_in_train"] = val["customer_id"].isin(train_ids)
keep = ["TransactionID", "customer_id", "split", "day", "isFraud", "amount_inr", "had_fraud_before", "seen_in_train"]
saved = []
for d, s in [(val, val_scores), (test, scores)]:
    act = apply_policy(MODEL_COST, d, s, calibrators, a, cutoffs)
    saved.append(d[keep].assign(model_probability=s[LIGHTGBM], rules_score=s[RULES],
                                logistic_probability=probability(LOGISTIC, s, calibrators), action=np.array(ACTIONS)[act]))
pd.concat(saved).to_parquet(PROCESSED / "scored.parquet", index=False)

for f in ("test_groups", "test_value_ranking", "test_calibration", "test_checks", "test_policies"):
    print(f"\n== {f}\n{pd.read_csv(OUT / (f + '.csv')).to_string(index=False)}")
m = pd.read_csv(OUT / "test_metrics.csv")
print(m[m.group == "All payments"].to_string(index=False))
print(m[(m.method == LIGHTGBM) & (m.group != "All payments")].to_string(index=False))
