"""Zuvopay: fraud review app (batch simulation on past data).

    .venv/bin/streamlit run app/streamlit_app.py
"""

import copy
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data import ACTIONS, REAL, cost_based_actions, load_config, payments, queue, results
from _policy import find_cutoff, genuine_interruption, simulated_cost

BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#c9c9c9"
ACTION_NAMES = {"approve": "Approve", "otp": "OTP", "block": "Block", "review": "Manual review"}
st.set_page_config(page_title="Zuvopay fraud review", layout="wide")


def chart(fig, title, height=320, grid=True):
    fig.update_layout(title=title, height=height, margin=dict(l=10, r=10, t=50, b=10), plot_bgcolor="white",
                      legend=dict(orientation="h", y=-0.2), font=dict(size=13))
    fig.update_yaxes(gridcolor="#ececec", showgrid=grid)
    st.plotly_chart(fig, width="stretch")


def bar(labels, values, colors, text, title, height=320):
    fig = go.Figure(go.Bar(y=labels, x=values, orientation="h", marker_color=colors, text=text, textposition="outside", cliponaxis=False))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(visible=False, range=[0, max(values) * 1.18])
    chart(fig, title, height, grid=False)


def overview():
    st.header("Overview: final test period, 30 days")
    policy = results("test_policies").set_index("policy")
    metric = results("test_metrics").query("group == 'All payments'").pivot(index="method", columns="measure", values="value")
    best, rules = policy.loc["Model, cost-based (recommended)"], policy.loc["Rules, cost-based"]
    c = st.columns(4)
    c[0].metric("Simulated cost", f"Rs {best.cost_lakh_inr / 100:.2f} crore",
                f"{100 * (best.cost_lakh_inr / rules.cost_lakh_inr - 1):.0f}% vs rules", delta_color="inverse")
    c[1].metric("Genuine payments interrupted", f"{best.genuine_interruption_pct:.2f}%", "Missed the 2% limit", delta_color="off", delta_arrow="off")
    c[2].metric("Fraud share of the daily top 1%", f"{metric.loc['LightGBM model', 'precision_at_capacity']:.0%}",
                f"rules: {metric.loc['Rules score', 'precision_at_capacity']:.0%}", delta_color="off", delta_arrow="off")
    c[3].metric("PR-AUC", f"{metric.loc['LightGBM model', 'pr_auc']:.3f}",
                f"rules: {metric.loc['Rules score', 'pr_auc']:.3f}", delta_color="off", delta_arrow="off")
    left, right = st.columns(2)
    with left:
        p = policy.reset_index().sort_values("cost_lakh_inr")
        bar(p.policy, p.cost_lakh_inr, [BLUE if "recommended" in x else GREY for x in p.policy],
            [f"{v:.0f}" for v in p.cost_lakh_inr], "Simulated cost by policy, Rs lakh (lower is better)")
    with right:
        m = metric.sort_values("pr_auc", ascending=False)
        bar(m.index, m.pr_auc, [BLUE if "LightGBM" in x else GREY for x in m.index], [f"{v:.2f}" for v in m.pr_auc],
            "How well each method ranks fraud (PR-AUC)")
    st.subheader("What the recommended policy did")
    counts = [int(best[f"{x}_count"]) for x in ACTIONS]
    st.dataframe(pd.DataFrame({"Action": [ACTION_NAMES[x] for x in ACTIONS], "Payments": [f"{n:,}" for n in counts],
                               "Share": [f"{100 * n / sum(counts):.1f}%" for n in counts]}), hide_index=True)


def review_queue():
    st.header("Review queue: flagged payments")
    q = queue()
    c = st.columns([2, 2, 2, 2])
    actions = c[0].multiselect("Action", ["otp", "block", "review"], ["otp", "block", "review"], format_func=ACTION_NAMES.get)
    low = c[1].number_input("Amount from (Rs)", 0, value=0, step=1000)
    order = c[2].selectbox("Sort by", ["Expected loss", "Fraud probability", "Amount", "Day"])
    only_ai = c[3].checkbox("Only cases with an AI note", value=True)
    show_truth = c[3].checkbox("Show true outcome", value=False,
                               help="Known only after fraud reports arrive. An analyst would not see this.")
    q = q[q["action"].isin(actions) & (q["amount_inr"] >= low)]
    if only_ai:
        q = q[q["summary"].notna()]
    column = {"Expected loss": "expected_loss_if_approved", "Fraud probability": "model_probability",
              "Amount": "amount_inr", "Day": "day"}[order]
    q = q.sort_values(column, ascending=order == "Day").reset_index(drop=True)
    st.caption(f"{len(q):,} payments. Select a row to open the case.")
    if q.empty:
        st.info("No payments match these filters.")
        return
    table = pd.DataFrame({"Case": q.case_id, "Day": q.day, "Amount (Rs)": q.amount_inr.round().astype(int),
                          "Fraud probability": (100 * q.model_probability).round(1), "Action": q.action.map(ACTION_NAMES),
                          "Expected loss if approved (Rs)": q.expected_loss_if_approved.round().astype(int)})
    if show_truth:
        table["True outcome"] = np.where(q.isFraud == 1, "Fraud", "Genuine")
    chosen = st.dataframe(table, hide_index=True, height=300, on_select="rerun", selection_mode="single-row",
                          column_config={"Fraud probability": st.column_config.NumberColumn(format="%.1f%%"),
                                         "Amount (Rs)": st.column_config.NumberColumn(format="localized"),
                                         "Expected loss if approved (Rs)": st.column_config.NumberColumn(format="localized")})
    case = q.iloc[chosen.selection.rows[0] if chosen.selection.rows else 0]

    st.subheader(f"Case {case.case_id}: {ACTION_NAMES[case.action]}")
    left, right = st.columns(2)
    with left:
        st.markdown(f"**Rs {case.amount_inr:,.0f}** · fraud probability **{case.model_probability:.1%}** · day {case.day}")
        st.markdown("**Why the score is high**")
        for r in json.loads(case.reasons):
            st.markdown(f"- {r['reason']} ({r['share_of_upward_push_pct']}% of the upward push)")
        if "masked" in case.reasons.replace('"masked"', ""):
            st.caption("Masked fields: Vesta does not disclose what they mean.")
        past = json.loads(case.fact_pack)["earlier_activity"]
        if "payments_last_30_days" in past:
            st.markdown(f"**Earlier activity (estimated customer):** {past['payments_last_24_hours']} payments in 24 hours, "
                        f"{past['payments_last_7_days']} in 7 days, {past['payments_last_30_days']} in 30 days")
    with right:
        if isinstance(case.summary, str):
            s = json.loads(case.summary)
            by = {"template used": "Template (the AI note failed its checks)", "demo": "Made-up example, not written by AI"}.get(
                case.result, "Written by AI, checked against the facts")
            st.markdown(f"**Case summary** · {by}")
            checks = s["what_to_check"] if isinstance(s["what_to_check"], list) else [s["what_to_check"]]
            st.markdown(f"**What happened.** {s['what_happened']}\n\n**Why it was flagged.** {s['why_flagged']}\n\n**What to check**\n"
                        + "\n".join(f"- {x}" for x in checks) + f"\n\n**What is unknown.** {s['unknown']}")
        else:
            st.info("No AI note for this case. 100 cases were chosen for notes.")


def simulator():
    st.header("Policy simulator")
    st.write("Change an assumption to see how the simulated cost moves. The cut-off is set on the validation period, "
             "then applied to the final test period. The model itself does not change.")
    a = copy.deepcopy(load_config())
    c = st.columns(3)
    a["otp"]["fraud_stopped_rate"] = c[0].slider("Fraud stopped by OTP (%)", 60, 95, 85) / 100
    a["otp"]["genuine_abandon_rate"] = c[0].slider("Genuine customers giving up at OTP (%)", 2, 15, 5) / 100
    a["costs"]["dispute_fee_inr"] = c[1].slider("Dispute fee (Rs)", 0, 3000, 1500, 100)
    a["costs"]["blocked_genuine_margin_share"] = c[1].slider("Margin lost on a refused payment (%)", 2, 20, 10) / 100
    a["limits"]["review_capacity_share"] = c[2].slider("Review capacity (% of daily payments)", 0.0, 3.0, 1.0, 0.5) / 100
    a["limits"]["interruption_target"] = c[2].slider("Interruption aimed for on validation (%)", 0.5, 3.0, 1.8, 0.1) / 100

    d = payments()
    val, test = (d[d["split"] == s].reset_index(drop=True) for s in ("validation", "final_test"))
    run = lambda x, cutoff: cost_based_actions(x["model_probability"], x["amount_inr"], x["day"], a, cutoff)
    cutoff = find_cutoff(lambda m: run(val, m), val["isFraud"], a, 0.0, 1e7)
    act = run(test, cutoff)
    y, amount = test["isFraud"].to_numpy(), test["amount_inr"].to_numpy()
    cost = simulated_cost(act, y, amount, a).sum() / 1e5
    nothing = simulated_cost(np.zeros(len(test), dtype=int), y, amount, a).sum() / 1e5
    cut = genuine_interruption(act, y, a)
    k = st.columns(4)
    k[0].metric("Simulated cost, 30 days", f"Rs {cost:,.1f} lakh")
    k[1].metric("If everything were approved", f"Rs {nothing:,.1f} lakh")
    k[2].metric("Simulated saving", f"{100 * (1 - cost / nothing):.0f}%")
    k[3].metric("Genuine payments interrupted", f"{100 * cut:.2f}%", "Within 2%" if cut <= .02 else "Above the 2% limit", delta_color="off", delta_arrow="off")
    n = [int((act == i).sum()) for i in range(1, 4)]
    bar(["OTP", "Block", "Manual review"], n, [BLUE, ORANGE, AQUA], [f"{v:,}" for v in n], "Payments sent to each action", 260)
    st.caption("Trying settings here on the test period is for exploring. The headline result uses the settings fixed before the test.")


def monitoring():
    st.header("Monitoring after training")
    w, psi = results("monitoring_weekly"), results("monitoring_psi")
    st.write("Weeks run from day 103 to day 182. The last week has only 3 days. Week 1 is the first week after training. "
             "Fraud reports can take up to 120 days to arrive.")
    left, right = st.columns(2)
    with left:
        st.subheader("Known straight away")
        fig = go.Figure(go.Scatter(x=w.week, y=w.alert_rate_pct, mode="lines+markers", line_color=BLUE))
        fig.update_yaxes(rangemode="tozero", title="% of payments")
        chart(fig, "Payments flagged by the policy")
        fig = go.Figure(go.Scatter(x=w.week, y=psi[psi.feature.str.startswith("model score")].psi, mode="lines+markers", line_color=BLUE))
        fig.add_hline(y=0.1, line_dash="dash", line_color="#666666", annotation_text="0.1 = moderate drift")
        fig.update_yaxes(rangemode="tozero", title="PSI")
        chart(fig, "Drift in the model score (against validation)")
    with right:
        st.subheader("Known only after fraud reports")
        fig = go.Figure(go.Scatter(x=w.week, y=w.genuine_interruption_pct, mode="lines+markers", line_color=ORANGE))
        fig.add_hline(y=2, line_dash="dash", line_color="#666666", annotation_text="2% limit")
        fig.update_yaxes(rangemode="tozero", title="% of genuine payments")
        chart(fig, "Genuine payments interrupted")
        fig = go.Figure([go.Scatter(x=w.week, y=w.precision_top1_pct, name="Precision (alerts that are fraud)", mode="lines+markers", line_color=BLUE),
                         go.Scatter(x=w.week, y=w.recall_top1_pct, name="Recall (fraud that is caught)", mode="lines+markers", line_color=ORANGE)])
        fig.update_yaxes(range=[0, 105], title="%")
        chart(fig, "Riskiest 1% of payments each day")
    st.warning("Score drift stayed very low while interruption went over its limit. Drift alone would not have warned the team.")
    st.subheader("Drift by feature (PSI against the train period)")
    st.dataframe(psi.pivot(index="feature", columns="week", values="psi").round(3))
    st.subheader("What if the cut-off were reset every week?")
    st.caption("A what-if test designed after the 2% miss was seen. It is not part of the headline result.")
    r = results("weekly_reset_what_if").query("test_week == 'all'")
    st.dataframe(pd.DataFrame({"Policy": r.policy, "Genuine payments interrupted": r.genuine_interruption_pct.map("{:.2f}%".format),
                               "Simulated cost, Rs lakh": r.cost_lakh_inr.round(1)}), hide_index=True)


page = st.navigation([st.Page(overview, title="Overview", url_path="overview", default=True),
                      st.Page(review_queue, title="Review queue", url_path="queue"),
                      st.Page(simulator, title="Policy simulator", url_path="simulator"),
                      st.Page(monitoring, title="Monitoring", url_path="monitoring")])
st.caption("**Zuvopay (fictional).** Batch simulation on past Vesta card payments, with placeholder costs. Not a live system.")
if not REAL:
    st.info("Demo mode: the queue and simulator use made-up payments, because the real data is not included in this repo.")
page.run()
