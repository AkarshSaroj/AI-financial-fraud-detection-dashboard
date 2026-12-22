"""Draw the charts used in outputs/sql_insights.md from the saved SQL results.

    .venv/bin/python scripts/04_sql_charts.py
"""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from _charts import BLUE, INK, ORANGE, bars
from _common import FIGURES, OUTPUTS

FIGURES.mkdir(parents=True, exist_ok=True)


def result(name):
    return pd.read_csv(OUTPUTS / "sql_results" / f"{name}.csv")


def save(fig, name):
    fig.savefig(FIGURES / f"{name}.png")
    plt.close(fig)


def paired_bars(ax, labels, first, second, names, title, fmt="{:.1f}"):
    """Two bars per label, with a legend and the value above each bar."""
    x = np.arange(len(labels))
    for offset, values, name, color in [(-0.2, first, names[0], BLUE), (0.2, second, names[1], ORANGE)]:
        ax.bar(x + offset, values, width=0.37, color=color, label=name)
        for i, v in enumerate(values):
            ax.annotate(fmt.format(v), (i + offset, v), xytext=(0, 3), textcoords="offset points",
                        ha="center", fontsize=9, color=INK)
    ax.set_xticks(x, labels)
    ax.set_title(title)
    ax.margins(y=0.2)
    ax.legend(loc="upper right")


# 1. Fraud over time. Weeks with under 7 days are part weeks, so they are left out.
weekly = result("01_fraud_over_time").query("days == 7")
fig, ax = plt.subplots(figsize=(8, 3.6))
for i, (split, d) in enumerate(weekly.groupby("split")):
    ax.plot(d.week, d.fraud_rate_pct, color=BLUE, marker="o")
    ax.annotate(split, (d.week.mean(), 5.0), ha="center", color=INK)
ax.set(ylim=(0, 5.4), xlabel="Relative week (full weeks only)", ylabel="Fraud rate, % of transactions",
       title="Fraud rate rose after week 4, then moved between 3% and 4.5%", xticks=range(1, 21, 2))
save(fig, "sql_01_fraud_over_time")

# 2. Products: rate and value tell different stories
seg = result("02_product_and_card")
product = seg[seg.segment_type == "product"].sort_values("fraud_rate_pct", ascending=False)
fig, axes = plt.subplots(1, 2, figsize=(10, 2.8))
bars(axes[0], "Product " + product.segment, product.fraud_rate_pct, "Fraud rate: product C is highest")
bars(axes[1], "Product " + product.segment, product.share_of_fraud_value_pct, "Share of fraud value: most is in W")
fig.tight_layout(w_pad=3)
save(fig, "sql_02_product")

# 3. Amount bands
amount = result("03_amount_band")
fig, ax = plt.subplots(figsize=(10, 3.8))
paired_bars(ax, ["under 1k", "1k-2.5k", "2.5k-5k", "5k-10k", "10k-25k", "25k-50k", "50k and over"],
            amount.share_of_fraud_count_pct, amount.share_of_fraud_value_pct,
            ("% of fraud transactions", "% of fraud value"), "A few large payments carry half of the fraud value")
ax.legend(loc="upper left")
ax.set_xlabel("Payment amount, Rs (k = thousand)")
save(fig, "sql_03_amount")

# 4. Account age and velocity, with and without the labelling effect
age = result("08_account_age").iloc[:5]
velocity = result("07_velocity").query("time_window == '24 hours'")
names = ("All transactions", "Customers with no earlier fraud")
fig, axes = plt.subplots(1, 2, figsize=(12, 4))
paired_bars(axes[0], [a[3:] for a in age.account_age], age.fraud_rate_pct, age.fraud_rate_no_earlier_fraud_pct,
            names, "Fraud rate (%) by account age")
paired_bars(axes[1], velocity.previous_transactions, velocity.fraud_rate_pct, velocity.fraud_rate_no_earlier_fraud_pct,
            names, "Fraud rate (%) by earlier payments in 24 hours")
axes[1].legend(loc="upper left")
axes[1].set_ylim(0, 9.5)
fig.tight_layout(w_pad=3)
save(fig, "sql_04_age_and_velocity")

# 5. Hour of day (relative)
hour = result("06_relative_hour")
fig, ax = plt.subplots(figsize=(8, 3.6))
ax.bar(hour.relative_hour, hour.fraud_rate_pct, width=0.7,
       color=[ORANGE if 5 <= h <= 10 else BLUE for h in hour.relative_hour])
ax.set(xlabel="Relative hour (not confirmed clock time)", ylabel="Fraud rate, % of transactions",
       title="Fraud rate is highest in the quietest hours (5-10, orange)", xticks=range(0, 24, 2))
save(fig, "sql_05_relative_hour")
