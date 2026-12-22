"""Draw the charts used in outputs/model_results.md and outputs/decision_policy.md.

    .venv/bin/python scripts/12_result_charts.py
"""

import matplotlib.pyplot as plt
import pandas as pd

from _charts import BLUE, GREY, INK, MUTED, bars
from _common import FIGURES, OUTPUTS

RESULTS = OUTPUTS / "results"


def save(fig, name):
    fig.savefig(FIGURES / f"{name}.png")
    plt.close(fig)


# 1. Ranking quality of every method
m = pd.read_csv(RESULTS / "test_metrics.csv").query("group == 'All payments' and measure == 'pr_auc'")
m = m.sort_values("value", ascending=False)
fig, ax = plt.subplots(figsize=(8, 2.8))
bars(ax, m.method, m.value, "PR-AUC on the final test period (higher is better)", fmt="{:.2f}",
     color=[BLUE if "LightGBM" in x else GREY for x in m.method])
save(fig, "model_01_pr_auc")

# 2. Do predicted probabilities match what happened?
c = pd.read_csv(RESULTS / "test_calibration.csv")
fig, ax = plt.subplots(figsize=(4.6, 4.4))
ax.plot([0, 1], [0, 1], color=MUTED, lw=1, ls="--")
ax.annotate("perfect match", (.36, .42), rotation=43, color=MUTED, fontsize=9)
ax.plot(c.predicted, c.actual, color=BLUE, marker="o")
ax.set(xlabel="Predicted fraud probability", ylabel="Actual fraud rate", xlim=(0, 1), ylim=(0, 1),
       title="Predictions run high above 0.2")
save(fig, "model_02_calibration")

# 3. Simulated cost of every policy
p = pd.read_csv(RESULTS / "test_policies.csv").sort_values("cost_lakh_inr")
fig, ax = plt.subplots(figsize=(8, 3.2))
bars(ax, p.policy, p.cost_lakh_inr, "Simulated cost over the 30 test days, Rs lakh (lower is better)", fmt="{:.0f}",
     color=[BLUE if "recommended" in x else GREY for x in p.policy])
save(fig, "policy_01_cost")
