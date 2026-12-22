"""How do the savings change if our placeholder assumptions are wrong?

For each changed assumption, cut-offs are set again on VALIDATION and the result is read on the final test period.
The model is not changed.

    .venv/bin/python scripts/10_sensitivity.py
"""

import copy

import joblib
import numpy as np
import pandas as pd

from _common import OUTPUTS, PROCESSED, load_config
from _methods import all_scores
from _policies import MODEL_COST, apply_policy, set_cutoffs
from _policy import genuine_interruption, simulated_cost

CHANGES = {
    ("otp", "fraud_stopped_rate"): [0.60, 0.70, 0.85, 0.95],
    ("otp", "genuine_abandon_rate"): [0.02, 0.05, 0.10, 0.15],
    ("costs", "dispute_fee_inr"): [500, 1500, 3000],
    ("costs", "blocked_genuine_margin_share"): [0.05, 0.10, 0.20],
    ("limits", "review_capacity_share"): [0.005, 0.01, 0.02, 0.03],
    ("review", "fraud_caught_rate"): [0.60, 0.80, 0.95],
}
base = load_config()
calibrators = joblib.load(PROCESSED / "calibrators.joblib")
load = lambda split: pd.read_parquet(PROCESSED / "features.parquet", filters=[("split", "=", split)]).reset_index(drop=True)
val, test = load("validation"), load("final_test")
val_scores, test_scores = all_scores(val), all_scores(test)
y, amount = test["isFraud"].to_numpy(), test["amount_inr"].to_numpy()

rows = []
for (section, name), values in CHANGES.items():
    for value in values:
        a = copy.deepcopy(base)
        a[section][name] = value
        cutoffs = set_cutoffs(val, val_scores, calibrators, a)
        cost, mix = {}, None
        for policy in ["Approve everything", *cutoffs]:
            act = apply_policy(policy, test, test_scores, calibrators, a, cutoffs)
            cost[policy] = simulated_cost(act, y, amount, a).sum() / 1e5
            if policy == MODEL_COST:
                mix = act
        rows.append({"assumption": name, "value": value, "base_case": value == base[section][name],
                     **{f"{p} (lakh)": c for p, c in cost.items()}, "cheapest": min(cost, key=cost.get),
                     "otp_count": (mix == 1).sum(), "block_count": (mix == 2).sum(), "review_count": (mix == 3).sum(),
                     "genuine_interruption_pct": 100 * genuine_interruption(mix, y, a)})
table = pd.DataFrame(rows).round(3)
table.to_csv(OUTPUTS / "results" / "sensitivity.csv", index=False)
print(table.to_string(index=False))
