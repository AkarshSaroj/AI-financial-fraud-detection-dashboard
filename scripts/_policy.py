"""Turn a fraud probability into one treatment per payment: approve, OTP, block or manual review.

Every payment gets EXACTLY ONE treatment, so no benefit is counted twice.

"Genuine interruption" counts genuine payments sent to OTP or blocked, plus the few an analyst wrongly declines.
A review itself is not an interruption: it is assumed to happen in the background, before the money moves.
"""

import numpy as np

from _metrics import daily_top

ACTIONS = ["approve", "otp", "block", "review"]


def losses(amount, a):
    """Rs lost when a fraud goes through, and when a genuine payment is refused."""
    fraud_loss = amount * a["costs"]["approved_fraud_loss_share"] + a["costs"]["dispute_fee_inr"]
    refusal_loss = amount * a["costs"]["blocked_genuine_margin_share"] + a["costs"]["blocked_genuine_goodwill_inr"]
    return fraud_loss, refusal_loss


def cost_table(p, amount, a):
    """Cost of each action (columns in the order of ACTIONS). Pass the probability to get the EXPECTED cost,
    or the true label (0 or 1) to get the simulated cost afterwards. A customer who gives up at OTP costs the same
    as a refused one."""
    fraud_loss, refusal_loss = losses(amount, a)
    approve = p * fraud_loss
    otp = p * (1 - a["otp"]["fraud_stopped_rate"]) * fraud_loss + (1 - p) * a["otp"]["genuine_abandon_rate"] * refusal_loss
    block = (1 - p) * refusal_loss
    review = (a["costs"]["manual_review_inr"] + p * (1 - a["review"]["fraud_caught_rate"]) * fraud_loss
              + (1 - p) * a["review"]["genuine_wrongly_blocked_rate"] * refusal_loss)
    return np.column_stack([approve, otp, block, review])


def cost_based_actions(p, amount, day, a, min_saving):
    """1. Interrupt when the expected saving per genuine customer disturbed is at least `min_saving` Rs.
       2. Use the cheaper of OTP and block for those.
       3. Send the payments where a review saves the most to analysts. Review REPLACES the first choice."""
    p, amount = np.asarray(p, float), np.asarray(amount, float)
    cost = cost_table(p, amount, a)
    row = np.arange(len(p))
    stronger = np.where(cost[:, 1] <= cost[:, 2], 1, 2)
    saving = cost[:, 0] - cost[row, stronger]
    action = np.where((saving > 0) & (saving / (1 - p) >= min_saving), stronger, 0)
    gain = cost[row, action] - cost[:, 3]
    queue = daily_top(day, gain, amount, a["limits"]["review_capacity_share"]) & (gain > 0)
    return np.where(queue, 3, action)


def threshold_actions(score, amount, day, a, cutoff):
    """One fixed cut-off: OTP at or above it. Analysts get the next highest scores."""
    otp = np.asarray(score) >= cutoff
    below = np.where(otp, -np.inf, score)
    queue = daily_top(day, below, amount, a["limits"]["review_capacity_share"]) & ~otp
    return np.where(queue, 3, otp.astype(int))


def genuine_interruption(action, y, a):
    genuine = np.asarray(y) == 0
    return (np.isin(action, [1, 2])[genuine].sum()
            + (action == 3)[genuine].sum() * a["review"]["genuine_wrongly_blocked_rate"]) / genuine.sum()


def simulated_cost(action, y, amount, a):
    """Cost of each payment given what it really was."""
    return cost_table(np.asarray(y, float), np.asarray(amount, float), a)[np.arange(len(action)), action]


def find_cutoff(make_actions, y, a, low, high):
    """Lowest cut-off that keeps genuine interruption at or below the target (used on validation only)."""
    target = a["limits"]["interruption_target"]
    for _ in range(50):
        middle = (low + high) / 2
        if genuine_interruption(make_actions(middle), y, a) > target:
            low = middle
        else:
            high = middle
    return high
