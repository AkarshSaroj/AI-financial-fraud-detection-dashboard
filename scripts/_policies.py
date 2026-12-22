"""The policies being compared. All use the same interruption target and the same review capacity."""

import numpy as np

from _methods import LIGHTGBM, LOGISTIC, RULES, logit
from _policy import cost_based_actions, find_cutoff, threshold_actions

MODEL_COST = "Model, cost-based (recommended)"
MODEL_CUT = "Model, one fixed cut-off"
RULES_COST = "Rules, cost-based"
RULES_CUT = "Rules, one fixed cut-off"
LOGISTIC_COST = "Logistic regression, cost-based"
SOURCE = {MODEL_COST: LIGHTGBM, MODEL_CUT: LIGHTGBM, RULES_COST: RULES, RULES_CUT: RULES, LOGISTIC_COST: LOGISTIC}


def probability(name, scores, calibrators):
    if name == LIGHTGBM:
        return scores[name]                                       # already calibrated
    if name == RULES:
        return np.clip(calibrators[name].predict(scores[name]), 1e-6, 1 - 1e-6)
    return calibrators[name].predict_proba(logit(scores[name]).reshape(-1, 1))[:, 1]


def actions_at(policy, df, scores, calibrators, a, cutoff):
    amount, day, name = df["amount_inr"].to_numpy(), df["day"].to_numpy(), SOURCE[policy]
    if policy in (MODEL_CUT, RULES_CUT):
        # Many payments share the same rules score, so ties are split by amount (larger first).
        score = scores[name] + (amount / 1e9 if name == RULES else 0)
        return threshold_actions(score, amount, day, a, cutoff)
    return cost_based_actions(probability(name, scores, calibrators), amount, day, a, cutoff)


def set_cutoffs(df, scores, calibrators, a):
    from functools import partial
    highest = {MODEL_CUT: 1.0, RULES_CUT: 100.0}
    return {policy: find_cutoff(partial(actions_at, policy, df, scores, calibrators, a), df["isFraud"], a,
                                0.0, highest.get(policy, 1e7)) for policy in SOURCE}


def apply_policy(policy, df, scores, calibrators, a, cutoffs):
    if policy == "Approve everything":
        return np.zeros(len(df), dtype=int)
    return actions_at(policy, df, scores, calibrators, a, cutoffs[policy])
