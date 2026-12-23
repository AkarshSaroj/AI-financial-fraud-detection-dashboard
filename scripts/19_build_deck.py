"""Build the deck for the head of risk: docs/Zuvopay_fraud_deck.pptx. Numbers are read from outputs/, not typed in.

    .venv/bin/python scripts/19_build_deck.py
"""

import json

import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_TICK_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Inches, Pt

from _common import OUTPUTS, ROOT, load_config

OUT = ROOT / "docs" / "Zuvopay_fraud_deck.pptx"
BLUE, ORANGE, AQUA = RGBColor(0x25, 0x7D, 0xE0), RGBColor(0xF4, 0x72, 0x30), RGBColor(0x00, 0x8F, 0x73)
LGREY, PALE = RGBColor(0xC8, 0xC8, 0xC8), RGBColor(0xF2, 0xF5, 0xFA)
INK, INK2 = RGBColor(0x19, 0x19, 0x19), RGBColor(0x59, 0x59, 0x59)
FONT = "Arial"
W, H, MARGIN = Inches(13.333), Inches(7.5), Inches(0.6)
prs = Presentation()
prs.slide_width, prs.slide_height = W, H
BLANK = prs.slide_layouts[6]


def text(slide, x, y, w, h, paras, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         fill=None):
    """paras: str or list of str / (str, dict) with optional keys size, color, bold, bullet, space."""
    box = slide.shapes.add_textbox(x, y, w, h)
    if fill is not None:
        box.fill.solid(); box.fill.fore_color.rgb = fill
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.08)
    tf.margin_top = tf.margin_bottom = Inches(0.05)
    if isinstance(paras, str):
        paras = [paras]
    for i, p in enumerate(paras):
        t, o = (p, {}) if isinstance(p, str) else p
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.space_after = Pt(o.get("space", 6))
        run = para.add_run()
        run.text = ("•  " + t) if o.get("bullet") else t
        f = run.font
        f.name, f.size, f.bold = FONT, Pt(o.get("size", size)), o.get("bold", bold)
        f.color.rgb = o.get("color", color)
    return box


def new_slide(title, kicker=None, notes=""):
    s = prs.slides.add_slide(BLANK)
    if kicker:
        text(s, MARGIN, Inches(0.3), W - 2 * MARGIN, Inches(0.4), kicker.upper(), size=14, color=BLUE, bold=True)
    text(s, MARGIN, Inches(0.6), W - 2 * MARGIN, Inches(1.0), title, size=24, bold=True)
    line = s.shapes.add_connector(1, MARGIN, Inches(1.58), W - MARGIN, Inches(1.58))
    line.line.color.rgb = BLUE; line.line.width = Pt(1.5)
    text(s, W - Inches(1.2), H - Inches(0.55), Inches(0.8), Inches(0.45), str(len(prs.slides)), size=14,
         color=INK2, align=PP_ALIGN.RIGHT)
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def source(slide, txt):
    text(slide, MARGIN, H - Inches(0.6), W - Inches(2.2), Inches(0.45), "Source: " + txt, size=14, color=INK2)


def bar_chart(slide, x, y, w, h, cats, vals, colors, fmt, gap=60, vmin=0):
    cd = CategoryChartData()
    cd.categories = cats
    cd.add_series("v", vals)
    ch = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, x, y, w, h, cd).chart
    ch.font.name, ch.font.size, ch.font.color.rgb = FONT, Pt(14), INK2
    ch.has_legend = False
    ch.has_title = False
    plot = ch.plots[0]
    plot.gap_width = gap
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = fmt, False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size, dl.font.name, dl.font.color.rgb = Pt(14), FONT, INK
    ser = plot.series[0]
    ser.invert_if_negative = False
    for i, c in enumerate(colors):
        pt = ser.points[i]
        pt.format.fill.solid(); pt.format.fill.fore_color.rgb = c
    va = ch.value_axis
    va.visible, va.tick_label_position = False, XL_TICK_LABEL_POSITION.NONE
    va.has_major_gridlines = False
    va.maximum_scale = max(vals) * 1.3
    va.minimum_scale = vmin
    ca = ch.category_axis
    ca.format.line.color.rgb = LGREY
    ca.tick_labels.font.size = Pt(14)
    ca.reverse_order = True
    # fixed plot area, so that long labels are never cut off
    area = ch._chartSpace.chart.plotArea
    for old in area.findall(qn("c:layout")):
        area.remove(old)
    area.insert(0, parse_xml(f'<c:layout {nsdecls("c")}><c:manualLayout><c:layoutTarget val="inner"/><c:xMode val="edge"/><c:yMode val="edge"/>'
                             '<c:x val="0.38"/><c:y val="0.02"/><c:w val="0.6"/><c:h val="0.94"/></c:manualLayout></c:layout>'))
    return ch


def box(slide, x, y, w, h, title, body, color=BLUE):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    shp.fill.solid(); shp.fill.fore_color.rgb = PALE
    shp.line.color.rgb = color; shp.line.width = Pt(1.25)
    shp.adjustments[0] = 0.08
    text(slide, x + Inches(0.05), y + Inches(0.05), w - Inches(0.1), Inches(0.45), title, size=17, bold=True, color=color)
    text(slide, x + Inches(0.05), y + Inches(0.5), w - Inches(0.1), h - Inches(0.55), body, size=16, color=INK)


def bullets(slide, x, y, w, h, items, size=17):
    text(slide, x, y, w, h, [(t, {"bullet": True, "space": 10}) for t in items], size=size)


# Numbers ---------------------------------------------------------------------------------------------------------------
RES, SQL = OUTPUTS / "results", OUTPUTS / "sql_results"
a = load_config()
metric = pd.read_csv(RES / "test_metrics.csv")
m = metric[metric["group"] == "All payments"].pivot(index="method", columns="measure", values="value")
groups = metric[(metric["method"] == "LightGBM model") & (metric["measure"] == "pr_auc")].set_index("group")["value"]
size = pd.read_csv(RES / "test_groups.csv").set_index("group")
pol = pd.read_csv(RES / "test_policies.csv").set_index("policy")
checks = pd.read_csv(RES / "test_checks.csv").set_index("check")["value"]
reset = pd.read_csv(RES / "weekly_reset_what_if.csv").query("test_week == 'all'").set_index("policy")
week = pd.read_csv(RES / "monitoring_weekly.csv")
drift = pd.read_csv(RES / "monitoring_psi.csv")
sens = pd.read_csv(RES / "sensitivity.csv")
reasons = pd.read_csv(RES / "reason_families.csv")
ai = json.loads((RES / "ai_summary_checks.json").read_text())
time, seg = pd.read_csv(SQL / "01_fraud_over_time.csv"), pd.read_csv(SQL / "02_product_and_card.csv").query("segment_type == 'product'").set_index("segment")
band, age = pd.read_csv(SQL / "03_amount_band.csv"), pd.read_csv(SQL / "08_account_age.csv")
model, rule, logit = m.loc["LightGBM model"], m.loc["Rules score"], m.loc["Logistic regression"]
best, rules, nothing = pol.loc["Model, cost-based (recommended)"], pol.loc["Rules, cost-based"], pol.loc["Approve everything"]
saving = 1 - best.cost_lakh_inr / rules.cost_lakh_inr
low, high = json.loads(checks["saving_vs_rules_cost_based_95"])
paid, fraud, value = time.transactions.sum(), time.fraud.sum(), time.fraud_lakh_inr.sum() / 100
big = band[band.amount_band.str.startswith(("6", "7"))]
n_test, n_fraud = int(size.loc["All payments", "transactions"]), int(size.loc["All payments", "fraud"])
crore = lambda lakh: f"Rs {lakh / 100:.2f} crore"
passed, retry = ai["results"].get("passed first time", 0), ai["results"].get("passed on retry", 0)
COL2 = MARGIN + Inches(6.25)

# 1 ----------------------------------------------------------------------------------------------------------------------
s = prs.slides.add_slide(BLANK)
text(s, MARGIN, Inches(1.7), W - 2 * MARGIN, Inches(1.5), "Stopping more fraud at a lower cost", size=38, bold=True)
text(s, MARGIN, Inches(3.5), Inches(11), Inches(1.4), [f"A fraud model and an approve / OTP / block policy cut simulated fraud cost by {saving:.0%} against rules. "
     f"It also missed one target: {best.genuine_interruption_pct:.2f}% of genuine payments were interrupted, against a limit of 2%."], size=20, color=INK2)
text(s, MARGIN, Inches(5.6), Inches(11), Inches(1.1), ["For the head of risk, Zuvopay", "Zuvopay is fictional. The data is real: Vesta e-commerce card payments (IEEE-CIS, Kaggle). Costs are placeholders."], size=14, color=INK2)

# 2 ----------------------------------------------------------------------------------------------------------------------
s = new_slide("Fraud costs money, and so does stopping good customers", "The problem")
box(s, MARGIN, Inches(1.9), Inches(3.85), Inches(1.9), "Missed fraud", f"We lose the full amount, plus an assumed Rs {a['costs']['dispute_fee_inr']:,} dispute fee.", ORANGE)
box(s, MARGIN + Inches(4.1), Inches(1.9), Inches(3.85), Inches(1.9), "Good customers stopped", "We lose the margin and some goodwill when a genuine payment is blocked or abandoned.", ORANGE)
box(s, MARGIN + Inches(8.2), Inches(1.9), Inches(3.85), Inches(1.9), "Limited analysts", "The team can review about 1% of payments a day, so it must pick the right ones.", ORANGE)
text(s, MARGIN, Inches(4.15), Inches(12), Inches(0.5), "Four targets, set before the test", size=18, bold=True)
bullets(s, MARGIN, Inches(4.7), Inches(12), Inches(2.1), ["Rank fraud at least twice as well as rules (PR-AUC)", "Catch more fraud value than rules with the same number of alerts",
        "Interrupt at most 2% of genuine payments", "Cost at least 25% less than rules"])

# 3 ----------------------------------------------------------------------------------------------------------------------
s = new_slide("Real card payments, tested on a later month the model never saw", "The data")
for i, (v, l) in enumerate([("590,540", "labelled payments over 182 days"), ("3.5%", "are fraud (20,663)"), (f"{n_test:,}", "payments in the final 30-day test, scored once")]):
    text(s, MARGIN + Inches(4.05 * i), Inches(1.8), Inches(3.9), Inches(0.8), v, size=38, bold=True, color=BLUE, align=PP_ALIGN.CENTER)
    text(s, MARGIN + Inches(4.05 * i), Inches(2.6), Inches(3.9), Inches(0.6), l, size=14, color=INK2, align=PP_ALIGN.CENTER)
bullets(s, MARGIN, Inches(3.55), Inches(12), Inches(3), [
    "Train on days 1-102, tune on days 117-138, test on days 153-182. The two-week gaps stop recent patterns from leaking.",
    "Many fields are masked by Vesta. We use them but never guess what they mean.",
    "There is no customer ID, so we estimate one from card code, billing area and account start day.",
    "Vesta also labels later payments linked to a fraud as fraud. We therefore report results for first frauds separately."])

# 4 ----------------------------------------------------------------------------------------------------------------------
s = new_slide("Most of the loss is on new accounts and large payments", "What the data shows")
w2, h2 = Inches(5.9), Inches(1.9)
box(s, MARGIN, Inches(1.95), w2, h2, f"{age.share_of_fraud_value_pct.iloc[0]:.0f}% of fraud value is on day one of an account", f"But so are {100 * age.transactions.iloc[0] / age.transactions.sum():.0f}% of all payments, so account age alone cannot be the rule.")
box(s, COL2, Inches(1.95), w2, h2, f"Rs 25,000+ is {big.share_of_fraud_value_pct.sum():.0f}% of fraud value", f"These are only {100 * big.transactions.sum() / band.transactions.sum():.0f}% of payments. Checks should follow the money, not just the fraud count.")
box(s, MARGIN, Inches(4.15), w2, h2, "The riskiest product is not the biggest loss", f"Product C has the highest fraud rate ({seg.loc['C', 'fraud_rate_pct']:.1f}%), but product W has {seg.loc['W', 'share_of_fraud_value_pct']:.0f}% of fraud value.")
box(s, COL2, Inches(4.15), w2, h2, "Many quick payments is a weak signal on its own", "It looks risky mainly because of how repeat fraud is labelled. Among customers with no earlier fraud, the effect disappears.")
source(s, f"{paid:,} payments, days 1-138. {int(fraud):,} frauds worth Rs {value:.1f} crore")

# 5 ----------------------------------------------------------------------------------------------------------------------
s = new_slide(f"The model ranks fraud {model.pr_auc / rule.pr_auc:.1f} times better than rules", "The model")
r = m.sort_values("pr_auc", ascending=False)["pr_auc"]
text(s, MARGIN, Inches(1.75), Inches(6.6), Inches(0.4), "PR-AUC on the final test (higher is better)", size=14, bold=True)
bar_chart(s, MARGIN, Inches(2.1), Inches(6.7), Inches(4.4), [x.replace(" (Isolation Forest, amount only)", "").replace(", many features", "") for x in r.index], list(r), [BLUE] + [LGREY] * 4, "0.000")
bullets(s, MARGIN + Inches(7.0), Inches(1.95), Inches(5.1), Inches(4.6), [
    f"In the riskiest 1% each day, {model.precision_at_capacity:.0%} were fraud (rules: {rule.precision_at_capacity:.0%}).",
    f"It works on new customers (PR-AUC {groups['Customer not seen in train']:.3f}) and on first frauds ({groups['No earlier fraud on this customer']:.3f}).",
    f"Logistic regression is a good, simpler option at {logit.pr_auc:.3f}. Good features matter more than the algorithm.",
    "The customer-history features we built added almost nothing. Vesta's own fields already carry that signal."], size=16)
source(s, f"final test, {n_test:,} payments, {n_fraud:,} frauds")

# 6 ----------------------------------------------------------------------------------------------------------------------
s = new_slide("Each payment gets the action with the lowest expected cost", "The policy")
cards = [("Approve", best.approve_count, "The expected loss is too small to justify a check.", BLUE), ("OTP", best.otp_count, "Medium risk, usually a large amount. Assumed to stop 85% of fraud.", BLUE),
         ("Block", best.block_count, "High risk. 72% of these were fraud.", ORANGE), ("Manual review", best.review_count, "Up to 1% a day, where an analyst saves the most money.", AQUA)]
outcome = pd.read_csv(OUTPUTS / "tableau" / "action_outcomes.csv").set_index(["Action", "Outcome"])["Share Of Action"]
assert round(100 * outcome["Block", "Fraud"]) == 72
for i, (t, n, d, c) in enumerate(cards):
    box(s, MARGIN + Inches(3.07 * i), Inches(1.9), Inches(2.9), Inches(2.5), t, [(f"{int(n):,} payments ({n / n_test:.1%})", {"bold": True}), d], c)
bullets(s, MARGIN, Inches(4.7), Inches(12), Inches(2), [
    "Expected cost uses the fraud probability, the amount and the cost of each mistake.",
    "A payment is interrupted only if that saves enough money for each good customer disturbed. This limit was set before the test.",
    f"Only {outcome['OTP', 'Fraud']:.0%} of OTP payments were fraud. OTP is used on large amounts, where even a modest risk is expensive."], size=16)

# 7 ----------------------------------------------------------------------------------------------------------------------
s = new_slide(f"Simulated cost falls {saving:.0%} against rules over 30 days", "Simulated impact")
p = pol.sort_values("cost_lakh_inr")
text(s, MARGIN, Inches(1.75), Inches(7), Inches(0.4), "Simulated cost, Rs lakh (lower is better)", size=14, bold=True)
bar_chart(s, MARGIN, Inches(2.1), Inches(7.2), Inches(4.4), [x.replace(" (recommended)", "").replace("Logistic regression", "Logistic") for x in p.index], list(p.cost_lakh_inr), [BLUE] + [LGREY] * 5, "0")
bullets(s, MARGIN + Inches(7.5), Inches(1.95), Inches(4.7), Inches(4.6), [
    f"{crore(best.cost_lakh_inr)}, against {crore(rules.cost_lakh_inr)} for rules and {crore(nothing.cost_lakh_inr)} if everything is approved.",
    f"The saving against rules is likely between {low:.0%} and {high:.0%}.",
    f"The policy stayed cheapest in all {len(sens)} cost cases we tried.",
    "This is a simulation on past data with placeholder costs. Nobody has saved this money yet."], size=16)
source(s, "final test, 30 days. All costs are assumptions in config/assumptions.yaml")
assert (sens.cheapest == "Model, cost-based (recommended)").all()

# 8 ----------------------------------------------------------------------------------------------------------------------
s = new_slide(f"We missed the 2% limit: {best.genuine_interruption_pct:.2f}% of genuine payments were interrupted", "The miss")
cd = CategoryChartData()
cd.categories = [str(x) for x in week.week]
cd.add_series("Genuine payments interrupted", week.genuine_interruption_pct / 100)
cd.add_series("2% limit", [0.02] * len(week))
text(s, MARGIN, Inches(1.75), Inches(7), Inches(0.4), "Genuine payments interrupted, by week after training", size=14, bold=True)
ch = s.shapes.add_chart(XL_CHART_TYPE.LINE, MARGIN, Inches(2.1), Inches(7.1), Inches(4.4), cd).chart
ch.font.size, ch.font.name, ch.font.color.rgb = Pt(14), FONT, INK2
ch.has_legend, ch.has_title = True, False
ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
ch.value_axis.minimum_scale, ch.value_axis.maximum_scale, ch.value_axis.major_unit = 0, 0.03, 0.01
ch.value_axis.tick_labels.number_format, ch.value_axis.tick_labels.number_format_is_linked = "0%", False
ch.value_axis.major_gridlines.format.line.color.rgb = LGREY
for ser, c in zip(ch.plots[0].series, (ORANGE, INK2)):
    ser.format.line.color.rgb, ser.format.line.width, ser.smooth = c, Pt(2.5), False
val = pd.read_csv(OUTPUTS / "model" / "policy_validation.csv").set_index("policy").loc["Model, cost-based (recommended)", "genuine_interruption_pct"]
top_drift = drift[drift.feature.str.startswith("model score")].psi.max()
fix, what = reset.loc["fixed cut-off (headline)"], reset.loc["reset weekly (what-if)"]
bullets(s, MARGIN + Inches(7.4), Inches(1.95), Inches(4.8), Inches(4.7), [
    f"The cut-off gave {val:.2f}% on the validation period. Cost-based rules also went over on the test ({rules.genuine_interruption_pct:.2f}%).",
    f"Score drift stayed very low (PSI at most {top_drift:.3f}), so a drift alarm would not have caught it. The exact cause is not proven.",
    f"What-if, designed after the miss: resetting the cut-off weekly gives {what.genuine_interruption_pct:.2f}%. Better, but still a miss, and Rs {what.cost_lakh_inr - fix.cost_lakh_inr:.1f} lakh dearer.",
    "A wider safety margin and regular recalibration are the next things to test."], size=16)
source(s, "days 103-182. The last week has only 3 days")

# 9 ----------------------------------------------------------------------------------------------------------------------
s = new_slide("Every flag comes with reasons, and AI writes a checked case note", "For the review team")
box(s, MARGIN, Inches(1.9), w2, Inches(2.7), "Reasons", [f"All {int(best.otp_count + best.block_count + best.review_count):,} flagged payments get up to four reasons from the model (SHAP).",
    f"In {reasons[reasons.meaning_masked].top_reason_pct.sum():.0f}% of cases the main reason is a masked Vesta field. We say so, and do not invent a meaning."])
box(s, COL2, Inches(1.9), w2, Inches(2.7), "AI case notes (Gemini)", [f"Tried on {ai['cases_done']} cases chosen by a fixed rule: {passed} passed all automatic checks first time, {retry} on a retry, "
    f"{ai['results'].get('template used', 0)} used a fixed template.", "Numbers, fields and actions are checked against the facts. The AI never sees the true outcome."], AQUA)
bullets(s, MARGIN, Inches(5.2), Inches(12), Inches(1.6), ["A review app shows the queue, the reasons, the note and the suggested action.",
    "We have not measured whether this saves analysts time. That needs a trial with real analysts."])

# 10 ---------------------------------------------------------------------------------------------------------------------
s = new_slide("What this work does not prove", "Limits")
bullets(s, MARGIN, Inches(1.95), Inches(12), Inches(4.8), [
    "Costs are placeholders. Rupee figures will change with Zuvopay's real margins, OTP results and dispute fees.",
    "The data is one company's e-commerce payments, converted at Rs 90 per US dollar. It is not Indian UPI or card data.",
    f"{size.loc['After an earlier fraud on this customer', 'fraud'] / n_fraud:.0%} of test frauds follow an earlier fraud on the same customer, partly because of Vesta's labelling.",
    "Above a 20% score the model is too confident. It needs recalibration before live use.",
    "Fraud reports can take up to 120 days, so true performance is only known late.",
    "This is a batch simulation. Speed, fraudsters adapting and fairness between customer groups were not tested."], size=18)

# 11 ---------------------------------------------------------------------------------------------------------------------
s = new_slide("Recommendation: run it silently next to the rules, then trial it", "Next step")
for i, (t, d) in enumerate([("1. Confirm the costs", "Replace the placeholders with finance's figures and rerun the policy."),
                            ("2. Run in shadow", "Score live payments without acting. Recalibrate and widen the margin until interruption stays under 2%."),
                            ("3. Trial on a share", "Randomly give some payments the new policy. Compare fraud loss, OTP drop-off and complaints with the rules.")]):
    box(s, MARGIN + Inches(4.1 * i), Inches(1.95), Inches(3.9), Inches(2.4), t, d)
text(s, MARGIN, Inches(4.95), Inches(12), Inches(0.5), "Decision needed", size=18, bold=True)
text(s, MARGIN, Inches(5.45), Inches(12), Inches(1.2), "Approve a shadow run, and name an owner in finance for the cost figures. We do not recommend going live while the 2% limit is being missed.", size=18)

OUT.parent.mkdir(exist_ok=True)
prs.save(OUT)
print(f"wrote {OUT.relative_to(ROOT)}: {len(prs.slides)} slides")
