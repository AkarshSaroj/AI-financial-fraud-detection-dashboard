"""Scoring measures used for every method, so all comparisons are like for like."""

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score


def daily_top(day, score, amount, share):
    """Flag the highest scores of each day, up to `share` of that day's payments. Ties go to the larger amount."""
    order = np.lexsort((-np.asarray(amount), -np.asarray(score), np.asarray(day)))
    days = np.asarray(day)[order]
    rank = pd.Series(days).groupby(days).cumcount().to_numpy()
    size = pd.Series(days).groupby(days).transform("size").to_numpy()
    flagged = np.zeros(len(order), dtype=bool)
    flagged[order] = rank < np.floor(size * share)
    return flagged


def top_within_interruption(score, amount, y, cap):
    """Flag from the highest score down until `cap` of the genuine payments are flagged. Ties go to the larger amount."""
    order = np.lexsort((-np.asarray(amount), -np.asarray(score)))
    genuine = np.asarray(y)[order] == 0
    flagged = np.zeros(len(order), dtype=bool)
    flagged[order] = np.cumsum(genuine) <= cap * genuine.sum()
    return flagged


def evaluate(df, score, review_share, interruption_cap, value_score=None):
    """df needs isFraud, day and amount_inr. value_score ranks by money at risk (probability x amount)."""
    y, amount, score = df["isFraud"].to_numpy(), df["amount_inr"].to_numpy(), np.asarray(score)
    top = daily_top(df["day"], score, amount, review_share)
    within_cap = top_within_interruption(score, amount, y, interruption_cap)
    result = {
        "transactions": len(y), "fraud": int(y.sum()), "fraud_rate": y.mean(),
        "pr_auc": average_precision_score(y, score), "roc_auc": roc_auc_score(y, score),
        "precision_at_capacity": y[top].mean(), "recall_at_capacity": y[top].sum() / y.sum(),
        "value_caught_at_capacity": (amount * y)[top].sum() / (amount * y).sum(),
        "recall_at_interruption_cap": y[within_cap].sum() / y.sum(),
    }
    if value_score is not None:
        by_value = daily_top(df["day"], value_score, amount, review_share)
        result["value_caught_ranked_by_value"] = (amount * y)[by_value].sum() / (amount * y).sum()
    return result
