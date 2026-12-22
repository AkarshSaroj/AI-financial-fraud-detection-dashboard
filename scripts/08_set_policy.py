"""Set every cut-off of the decision policies on validation, and save them. The final test period is not loaded.

    .venv/bin/python scripts/08_set_policy.py
"""

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from _common import PROCESSED, load_config
from _methods import LIGHTGBM, LOGISTIC, MODEL_DIR, RULES, all_scores, fingerprints, logit
from _policies import apply_policy, set_cutoffs
from _policy import genuine_interruption, simulated_cost

a = load_config()
val = pd.read_parquet(PROCESSED / "features.parquet", filters=[("split", "=", "validation")]).reset_index(drop=True)
y = val["isFraud"].to_numpy()
scores = all_scores(val)

# Baselines also get calibrated probabilities, so every method can use the same cost engine.
calibrators = {
    RULES: IsotonicRegression(out_of_bounds="clip").fit(scores[RULES], y),
    LOGISTIC: LogisticRegression(alpha=1e-6).fit(logit(scores[LOGISTIC]).reshape(-1, 1), y),
}
joblib.dump(calibrators, PROCESSED / "calibrators.joblib")

cutoffs = set_cutoffs(val, scores, calibrators, a)
(MODEL_DIR / "policy_cutoffs.json").write_text(json.dumps(cutoffs, indent=1))
(MODEL_DIR / "frozen_files.json").write_text(json.dumps(fingerprints(), indent=1))

rows = []
for policy in ["Approve everything", *cutoffs]:
    action = apply_policy(policy, val, scores, calibrators, a, cutoffs)
    rows.append({"policy": policy, "cost_lakh_inr": simulated_cost(action, y, val["amount_inr"], a).sum() / 1e5,
                 "genuine_interruption_pct": 100 * genuine_interruption(action, y, a),
                 **{f"{n}_pct": 100 * np.mean(action == i) for i, n in enumerate(["approve", "otp", "block", "review"])}})
table = pd.DataFrame(rows).round(3)
table.to_csv(MODEL_DIR / "policy_validation.csv", index=False)
print(table.to_string(index=False))

# How far does interruption move after a cut-off is set? Set on the first half of validation, measure on the second.
first, second = val["day"] <= 127, val["day"] > 127
half = lambda mask: (val[mask].reset_index(drop=True), {k: v[mask.to_numpy()] for k, v in scores.items()})
(v1, s1), (v2, s2) = half(first), half(second)
c1 = set_cutoffs(v1, s1, calibrators, a)
for policy in c1:
    moved = genuine_interruption(apply_policy(policy, v2, s2, calibrators, a, c1), v2["isFraud"], a)
    print(f"{policy:<40} aimed for {a['limits']['interruption_target']:.1%}, got {moved:.2%} in the following 11 days")
