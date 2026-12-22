"""Write the small aggregated tables behind the Tableau dashboards. No row-level data goes into them.

    .venv/bin/python scripts/17_tableau_extracts.py
"""

import pandas as pd

from _common import OUTPUTS, PROCESSED

SQL, RES, OUT = OUTPUTS / "sql_results", OUTPUTS / "results", OUTPUTS / "tableau"
OUT.mkdir(exist_ok=True)
BEST = "Model, cost-based (recommended)"
# Shorter names, so that chart labels are not cut off
SHORT = {BEST: "Model, cost-based", "Model, one fixed cut-off": "Model, one cut-off", "Rules, one fixed cut-off": "Rules, one cut-off",
         "Logistic regression, cost-based": "Logistic, cost-based", "Old v1 method (Isolation Forest, amount only)": "Old v1 method",
         "Isolation Forest, many features": "Isolation Forest", "Customer seen in train": "Seen in training",
         "Customer not seen in train": "New customer", "No earlier fraud on this customer": "No earlier fraud",
         "After an earlier fraud on this customer": "After earlier fraud", "Card and address codes": "Card/address codes"}


def save(name, frame):
    frame.to_csv(OUT / f"{name}.csv", index=False)
    print(f"{name}.csv: {len(frame)} rows")


# What happened to each group of payments in the final test (counts only)
test = pd.read_parquet(PROCESSED / "scored.parquet", columns=["split", "action", "isFraud"]).query("split == 'final_test'")
names = {"otp": "OTP", "block": "Block", "review": "Manual review"}
outcome = test[test["action"] != "approve"].groupby(["action", "isFraud"]).size().rename("Payments").reset_index()
outcome["Action"], outcome["Outcome"] = outcome["action"].map(names), outcome["isFraud"].map({0: "Genuine", 1: "Fraud"})
outcome["Share Of Action"] = (outcome["Payments"] / outcome.groupby("action")["Payments"].transform("sum")).round(4)
save("action_outcomes", outcome[["Action", "Outcome", "Payments", "Share Of Action"]])

# Fraud overview: days 1-138 (train and validation periods), the same tables as in sql_insights.md
time = pd.read_csv(SQL / "01_fraud_over_time.csv").groupby("week")[["transactions", "fraud"]].sum().reset_index()
time["Fraud Rate"] = (time["fraud"] / time["transactions"]).round(5)
save("fraud_by_week", time.rename(columns={"week": "Week", "transactions": "Payments", "fraud": "Fraud"}).astype({"Fraud": int}))

parts = [pd.read_csv(SQL / f"{f}.csv") for f in ("02_product_and_card", "04_email_domain", "05_device_and_identity")]
seg = pd.concat(parts)
label = {"product": "Product", "card type": "Card type", "card network": "Card network", "device type": "Device type"}
seg = seg[seg["segment_type"].isin(label)]
save("fraud_by_segment", pd.DataFrame({"Segment Type": seg["segment_type"].map(label), "Segment": seg["segment"],
                                       "Payments": seg["transactions"], "Fraud Rate": (seg["fraud_rate_pct"] / 100).round(4)}))
band = pd.read_csv(SQL / "03_amount_band.csv")
band["amount_band"] = ["1. <1K", "2. 1-2.5K", "3. 2.5-5K", "4. 5-10K", "5. 10-25K", "6. 25-50K", "7. 50K+"]
save("fraud_by_amount", pd.concat([pd.DataFrame({"Amount Band": band["amount_band"], "Measure": m, "Share": (band[c] / 100).round(4)})
                                   for m, c in [("Number of frauds", "share_of_fraud_count_pct"), ("Fraud value", "share_of_fraud_value_pct")]]))
after = pd.read_csv(SQL / "10_after_first_fraud.csv")
save("after_first_fraud", pd.DataFrame({"Time After First Fraud": after["time_after_first_fraud"],
                                        "Fraud Rate": (after["fraud_rate_pct"] / 100).round(4)}))

# Model and policy: final test
metric = pd.read_csv(RES / "test_metrics.csv")
overall = metric[metric["group"] == "All payments"].pivot(index="method", columns="measure", values="value").reset_index()
save("method_comparison", pd.DataFrame({"Method": overall["method"].replace(SHORT), "PR AUC": overall["pr_auc"],
                                        "Precision In Top 1 Pct": overall["precision_at_capacity"],
                                        "Is Model": (overall["method"] == "LightGBM model").map({True: "Yes", False: "No"})}))
policy = pd.read_csv(RES / "test_policies.csv")
save("policy_comparison", pd.DataFrame({"Policy": policy["policy"].replace(SHORT), "Simulated Cost Rs Lakh": policy["cost_lakh_inr"],
                                        "Genuine Interrupted": (policy["genuine_interruption_pct"] / 100).round(4),
                                        "Is Recommended": (policy["policy"] == BEST).map({True: "Yes", False: "No"})}))
group = metric[(metric["method"] == "LightGBM model") & (metric["measure"] == "pr_auc") & (metric["group"] != "All payments")]
save("model_by_group", pd.DataFrame({"Customer Group": group["group"].replace(SHORT), "PR AUC": group["value"]}))

best, rules = policy.set_index("policy").loc[BEST], policy.set_index("policy").loc["Rules, cost-based"]
m = overall.set_index("method")
model, rule = m.loc["LightGBM model"], m.loc["Rules score"]
save("targets", pd.DataFrame([
    ["1. PR-AUC: 2x rules or more", f"{model.pr_auc / rule.pr_auc:.1f}x", "Met"],
    ["2. Fraud value: beat rules", f"{model.value_caught_at_capacity:.1%} vs {rule.value_caught_at_capacity:.1%}", "Met"],
    ["3. Interruption: 2% or less", f"{best.genuine_interruption_pct:.2f}%", "MISSED"],
    ["4. Cost: 25% below rules", f"{1 - best.cost_lakh_inr / rules.cost_lakh_inr:.0%} lower", "Met"]],
    columns=["Target", "Result", "Status"]))

# Review operations
week = pd.read_csv(RES / "monitoring_weekly.csv")
save("weekly_alerts", pd.DataFrame({"Week": week["week"], "Alert Rate": (week["alert_rate_pct"] / 100).round(5)}))
save("weekly_interruption", pd.concat([
    pd.DataFrame({"Week": week["week"], "Series": "Genuine payments interrupted", "Rate": (week["genuine_interruption_pct"] / 100).round(5)}),
    pd.DataFrame({"Week": week["week"], "Series": "2% limit", "Rate": 0.02})]))
fam = pd.read_csv(RES / "reason_families.csv").query("top_reason_pct > 0.3")
save("top_reasons", pd.DataFrame({"Reason": fam["family"].replace(SHORT).str.replace(" fields", "") + fam["meaning_masked"].map({True: " (masked)", False: ""}),
                                  "Share As Main Reason": (fam["top_reason_pct"] / 100).round(4)}))
reset = pd.read_csv(RES / "weekly_reset_what_if.csv").query("test_week == 'all'")
save("weekly_reset", pd.DataFrame({"Cut-off": ["Fixed (headline)", "Reset weekly (what-if)"],
                                   "Genuine Interrupted": (reset["genuine_interruption_pct"] / 100).round(4)}))

# Headline tiles
total = pd.concat([pd.read_csv(SQL / "01_fraud_over_time.csv")])
paid, fraud, lakh = total["transactions"].sum(), total["fraud"].sum(), total["fraud_lakh_inr"].sum()
flagged = int(best.otp_count + best.block_count + best.review_count)
save("kpis", pd.DataFrame([
    ["Payments", f"{paid:,}", "Payments, days 1-138"],
    ["Fraud rate", f"{fraud / paid:.2%}", f"Fraud rate ({int(fraud):,} frauds)"],
    ["Fraud value", f"Rs {lakh / 100:.1f} crore", "Fraud value (converted at Rs 90 per US dollar)"],
    ["First day share", f"{pd.read_csv(SQL / '08_account_age.csv').share_of_fraud_value_pct.iloc[0]:.0f}%", "of fraud value is on an account's first day"],
    ["PR-AUC", f"{model.pr_auc:.3f}", f"PR-AUC (rules: {rule.pr_auc:.3f})"],
    ["Top 1 pct", f"{model.precision_at_capacity:.0%}", f"of the riskiest 1% were fraud (rules: {rule.precision_at_capacity:.0%})"],
    ["Cost", f"Rs {best.cost_lakh_inr / 100:.2f} crore", f"Simulated cost, {1 - best.cost_lakh_inr / rules.cost_lakh_inr:.0%} below rules"],
    ["Interruption", f"{best.genuine_interruption_pct:.2f}%", "Genuine interrupted: MISSED the 2% target"],
    ["Flagged", f"{flagged:,}", f"Payments flagged ({flagged / test.shape[0]:.1%} of {test.shape[0]:,})"],
    ["OTP", f"{int(best.otp_count):,}", "Sent to OTP"],
    ["Blocked", f"{int(best.block_count):,}", "Blocked"],
    ["Reviewed", f"{int(best.review_count):,}", "Sent to manual review"]], columns=["Metric", "Display", "Caption"]))
