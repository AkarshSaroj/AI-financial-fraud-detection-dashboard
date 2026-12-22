"""Build the Tableau workbook (3 dashboards) from the tables in outputs/tableau/.

Writes outputs/tableau/Zuvopay_fraud_dashboards.twbx with the data packed inside, so it opens in Tableau Public.
The XML writer is reused from my churn project. The dashboards are defined in build_sheets() and build_dashboards().

    .venv/bin/python scripts/18_build_tableau_workbook.py
"""

import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import pandas as pd

from _common import OUTPUTS

SRC = OUTPUTS / "tableau"
TWBX = SRC / "Zuvopay_fraud_dashboards.twbx"
PACKED_DIR, PACKED_EXTRACT_DIR = "Data/tableau", "Data/Extracts"
BLUE, GREY, DARK, TEXT2, ORANGE, AQUA = "#257de0", "#c9c9c9", "#333333", "#666666", "#f47230", "#00b894"
W, H = 1366, 768
PCT1, PCT2, PCT0, NUM3 = "p0.0%", "p0.00%", "p0%", "n#,##0.000"

# id: (caption, csv file, {column: number format}, columns to treat as labels rather than numbers)
DATASOURCES = {
    "KP": ("Headline numbers", "kpis.csv", {}, []),
    "FW": ("Fraud by week", "fraud_by_week.csv", {"Fraud Rate": PCT1}, ["Week"]),
    "FS": ("Fraud by segment", "fraud_by_segment.csv", {"Fraud Rate": PCT1, "Payments": "n#,##0"}, []),
    "FA": ("Fraud by amount", "fraud_by_amount.csv", {"Share": PCT0}, []),
    "AF": ("After first fraud", "after_first_fraud.csv", {"Fraud Rate": PCT0}, []),
    "MC": ("Method comparison", "method_comparison.csv", {"PR AUC": NUM3, "Precision In Top 1 Pct": PCT0}, []),
    "PC": ("Policy comparison", "policy_comparison.csv", {"Simulated Cost Rs Lakh": "n#,##0", "Genuine Interrupted": PCT2}, []),
    "MG": ("Model by group", "model_by_group.csv", {"PR AUC": NUM3}, []),
    "TG": ("Targets", "targets.csv", {}, []),
    "AO": ("Action outcomes", "action_outcomes.csv", {"Share Of Action": PCT0, "Payments": "n#,##0"}, []),
    "WA": ("Weekly alerts", "weekly_alerts.csv", {"Alert Rate": PCT1}, ["Week"]),
    "WI": ("Weekly interruption", "weekly_interruption.csv", {"Rate": PCT1}, ["Week"]),
    "TR": ("Top reasons", "top_reasons.csv", {"Share As Main Reason": PCT1}, []),
    "WR": ("Weekly reset", "weekly_reset.csv", {"Genuine Interrupted": PCT2}, []),
}
DS_NAME = {k: f"federated.pr{k.lower()}0000000000000000000000" for k in DATASOURCES}
DERIV = {"none": "None", "sum": "Sum", "attr": "Attribute"}
SHEETS, ROW_COUNTS = [], {}


def a(v):
    return quoteattr(str(v))


def infer_columns(csv):
    df = pd.read_csv(csv)
    kind = lambda c: "integer" if pd.api.types.is_integer_dtype(df[c]) else "real" if pd.api.types.is_float_dtype(df[c]) else "string"
    return [(c, kind(c)) for c in df.columns]


COLUMNS = {k: infer_columns(SRC / v[1]) for k, v in DATASOURCES.items()}


def col_meta(ds, field):
    """(datatype, role, type) of a field."""
    dtype = dict(COLUMNS[ds])[field]
    if field in DATASOURCES[ds][3]:
        return dtype, "dimension", "ordinal"
    return (dtype, "measure", "quantitative") if dtype in ("integer", "real") else (dtype, "dimension", "nominal")


def column_xml(ds, field, indent="      "):
    dtype, role, typ = col_meta(ds, field)
    fmt = DATASOURCES[ds][2].get(field)
    attrs = f"datatype={a(dtype)} " + (f"default-format={a(fmt)} " if fmt else "") + f"name={a('[' + field + ']')} role={a(role)} type={a(typ)}"
    return f"{indent}<column {'aggregation=' + a('Sum') + ' ' if role == 'measure' else ''}{attrs} />\n"


def palette_xml(ds):
    """Colour maps live in the data source (as Tableau saves them), keyed by field instance."""
    maps = {}
    for sh in SHEETS:
        if sh.ds == ds:
            for ref, mp in sh.colors.items():
                maps.setdefault(ref.split("].[", 1)[1][:-1], {}).update(mp)
    if not maps:
        return "", ""
    out = []
    for inst in maps:
        deriv, fld, kind = inst.split(":", 2)
        typ = {"qk": "quantitative", "ok": "ordinal", "nk": "nominal"}[kind]
        out.append(f"      <column-instance column={a('[' + fld + ']')} derivation={a(DERIV[deriv])} "
                   f"name={a('[' + inst + ']')} pivot='key' type={a(typ)} />\n")
    inst_xml, out = "".join(out), []
    out.append("      <style>\n        <style-rule element='mark'>\n")
    for inst, mp in maps.items():
        out.append(f"          <encoding attr='color' field={a('[' + inst + ']')} type='palette'>\n")
        out += [f"            <map to={a(h)}>\n              <bucket>{escape(chr(34) + k + chr(34))}</bucket>\n"
                "            </map>\n" for k, h in mp.items()]
        out.append("          </encoding>\n")
    out.append("        </style-rule>\n      </style>\n")
    return inst_xml, "".join(out)


def datasource_xml(ds):
    caption, fname = DATASOURCES[ds][:2]
    conn = f"textscan.pr{ds.lower()}"
    table = fname.replace(".csv", "#csv")
    cols = "".join(
        f"            <column datatype={a(t)} name={a(c)} ordinal='{i}' />\n" for i, (c, t) in enumerate(COLUMNS[ds]))
    out = [f"    <datasource caption={a(caption)} inline='true' name={a(DS_NAME[ds])} version='18.1'>\n",
           "      <connection class='federated'>\n        <named-connections>\n",
           f"          <named-connection caption={a(fname)} name={a(conn)}>\n",
           f"            <connection class='textscan' directory={a(PACKED_DIR)} filename={a(fname)} password='' server='' />\n",
           "          </named-connection>\n        </named-connections>\n",
           f"        <relation connection={a(conn)} name={a(fname)} table={a('[' + table + ']')} type='table'>\n",
           "          <columns character-set='UTF-8' header='yes' locale='en_US' separator=','>\n",
           cols,
           "          </columns>\n        </relation>\n      </connection>\n",
           "      <aliases enabled='yes' />\n"]
    for c, _ in COLUMNS[ds]:
        out.append(column_xml(ds, c))
    inst, style = palette_xml(ds)
    out.append(inst)                        # order Tableau requires: column*, column-instance*, extract, style
    out.append(extract_xml(ds))
    out.append(style)
    out.append("    </datasource>\n")
    return "".join(out)


class Sheet:
    def __init__(self, name, ds, mark, title=None, aggregate=True):
        self.name, self.ds, self.mark, self.title, self.aggregate = name, ds, mark, title, aggregate
        self.instances = {}      # field instance name -> (field, deriv, kind)
        self.rows, self.cols = [], []
        self.encodings = []      # (attr, ref)
        self.filters = []        # xml strings
        self.slices = []
        self.sorts = []
        self.colors = {}         # ref -> {value: hex}
        self.label = None        # list of runs
        self.mark_color = None
        self.show_labels = False
        self.styles = []         # extra worksheet style-rule xml
        self.tooltip = None

    def f(self, field, deriv="none", kind=None):
        """Reference to a field instance, e.g. [ds].[sum:Units:qk]."""
        if kind is None:
            dtype, role, typ = col_meta(self.ds, field)
            kind = "qk" if (role == "measure" or deriv != "none") and typ == "quantitative" else (
                "ok" if typ == "ordinal" else "nk")
            if deriv == "sum":
                kind = "qk"
        name = f"{deriv}:{field}:{kind}"
        self.instances[name] = (field, deriv, kind)
        return f"[{DS_NAME[self.ds]}].[{name}]"

    def filter_members(self, field, values, kind=None):
        ref = self.f(field, "none", kind)
        level = ref.split("].[", 1)[1][:-1]
        q = lambda v: v if isinstance(v, bool) or str(v).lstrip("-").isdigit() else '"' + str(v) + '"'
        vals = [("true" if v else "false") if isinstance(v, bool) else q(v) for v in values]
        if len(vals) == 1:
            gf = (f"<groupfilter function='member' level={a('[' + level + ']')} member={a(vals[0])} "
                  "user:ui-domain='database' user:ui-enumeration='inclusive' user:ui-marker='enumerate' />")
        else:
            inner = "".join(f"<groupfilter function='member' level={a('[' + level + ']')} member={a(v)} />" for v in vals)
            gf = (f"<groupfilter function='union' user:ui-domain='database' user:ui-enumeration='inclusive' "
                  f"user:ui-marker='enumerate'>{inner}</groupfilter>")
        self.filters.append(f"<filter class='categorical' column={a(ref)}>{gf}</filter>")
        self.slices.append(ref)

    def xml(self):
        ds = DS_NAME[self.ds]
        dep = []
        used = sorted({fld for fld, _, _ in self.instances.values()})
        for fld in used:
            dep.append(column_xml(self.ds, fld, "            "))
        for name, (fld, deriv, kind) in sorted(self.instances.items()):
            typ = {"qk": "quantitative", "ok": "ordinal", "nk": "nominal"}[kind]
            dep.append(f"            <column-instance column={a('[' + fld + ']')} derivation={a(DERIV[deriv])} "
                       f"name={a('[' + name + ']')} pivot='key' type={a(typ)} />\n")
        title = ""
        if self.title:
            title = ("      <layout-options>\n        <title>\n          <formatted-text>\n"
                     f"            <run bold='true' fontsize='11'>{escape(self.title)}</run>\n"
                     "          </formatted-text>\n        </title>\n      </layout-options>\n")
        enc = "".join(f"              <{attr} column={a(ref)} />\n" for attr, ref in self.encodings)
        label = ""
        if self.label:
            runs = "".join(f"<run{''.join(f' {k}={a(v)}' for k, v in r[1].items())}>{escape(r[0]).replace(chr(10), '&#10;')}</run>"
                           for r in self.label)
            label = f"            <customized-label>\n              <formatted-text>{runs}</formatted-text>\n            </customized-label>\n"
        tip = ""
        if self.tooltip:
            runs = "".join(f"<run{''.join(f' {k}={a(v)}' for k, v in r[1].items())}>{escape(r[0])}</run>"
                           for r in self.tooltip)
            tip = f"            <customized-tooltip>\n              <formatted-text>{runs}</formatted-text>\n            </customized-tooltip>\n"
        mark_fmt = []
        if self.show_labels or self.label:
            mark_fmt.append("<format attr='mark-labels-show' value='true' /><format attr='mark-labels-cull' value='false' />")
        if self.mark_color:
            mark_fmt.append(f"<format attr='mark-color' value={a(self.mark_color)} />")
        pane_style = ""
        if mark_fmt:
            pane_style = ("            <style>\n              <style-rule element='mark'>" + "".join(mark_fmt) +
                          "</style-rule>\n            </style>\n")
        style = "        <style>\n" + "".join(self.styles) + "        </style>\n" if self.styles else "        <style />\n"
        slices = ""
        if self.slices:
            slices = "          <slices>\n" + "".join(f"            <column>{s}</column>\n" for s in self.slices) + "          </slices>\n"
        rows = " / ".join(self.rows)
        cols = " / ".join(self.cols)
        rows = f"({rows})" if len(self.rows) > 1 else rows
        cols = f"({cols})" if len(self.cols) > 1 else cols
        dsl = f"            <datasource caption={a(DATASOURCES[self.ds][0])} name={a(ds)} />\n"
        return (f"    <worksheet name={a(self.name)}>\n{title}      <table>\n        <view>\n"
                f"          <datasources>\n{dsl}          </datasources>\n"
                f"          <datasource-dependencies datasource={a(ds)}>\n{''.join(dep)}          </datasource-dependencies>\n"
                + "".join(f"          {x}\n" for x in self.filters) + "".join(f"          {x}\n" for x in self.sorts)
                + slices + f"          <aggregation value={a('true' if self.aggregate else 'false')} />\n        </view>\n"
                + style +
                f"        <panes>\n          <pane>\n            <view>\n              <breakdown value='auto' />\n            </view>\n"
                f"            <mark class={a(self.mark)} />\n            <encodings>\n{enc}            </encodings>\n"
                f"{label}{tip}{pane_style}          </pane>\n        </panes>\n"
                f"        <rows>{rows}</rows>\n        <cols>{cols}</cols>\n      </table>\n    </worksheet>\n")


def kpi_tile(metric, caption, color=BLUE):
    s = Sheet(f"KPI {metric}", "KP", "Text")
    ref = s.f("Display", "attr")
    s.encodings.append(("text", ref))
    s.label = [(f"<{ref}>", {"bold": "true", "fontcolor": color, "fontsize": "24"}),
               ("Æ\n", {}), (caption, {"fontcolor": TEXT2, "fontsize": "9"})]
    s.styles.append("          <style-rule element='cell'><format attr='text-align' value='center' />"
                    "<format attr='vertical-align' value='center' /></style-rule>\n")
    s.filter_members("Metric", [metric])
    return s

def bar(name, ds, title, label, value, colour=BLUE, highlight=None, order="DESC", tips=()):
    """A horizontal bar chart with value labels. highlight = a Yes/No column that picks out one bar in blue."""
    s = Sheet(name, ds, "Bar", title)
    row, val = s.f(label), s.f(value, "sum")
    s.rows, s.cols = [row], [val]
    s.encodings.append(("text", val))
    s.encodings += [("tooltip", s.f(t, "sum")) for t in tips]
    s.show_labels = True
    if highlight:
        flag = s.f(highlight)
        s.encodings.append(("color", flag))
        s.colors[flag] = {"Yes": BLUE, "No": GREY}
    else:
        s.mark_color = colour
    if order:
        s.sorts.append(f"<sort class='computed' column={a(row)} direction={a(order)} using={a(val)} />")
    return s


def by_series(name, ds, mark, title, x, series, value, colours, side_by_side=False):
    """A chart with one colour per series."""
    s = Sheet(name, ds, mark, title)
    across, ser, val = s.f(x), s.f(series), s.f(value, "sum")
    s.cols, s.rows = [across, ser] if side_by_side else [across], [val]
    s.encodings.append(("color", ser))
    s.colors[ser] = colours
    if mark == "Bar":
        s.encodings.append(("text", val))
        s.show_labels = True
    return s


def line(name, ds, title, x, value, colour=BLUE):
    s = Sheet(name, ds, "Line", title)
    s.cols, s.rows, s.mark_color = [s.f(x)], [s.f(value, "sum")], colour
    return s


def build_sheets():
    red_flags = ("Interruption", "Fraud value")
    out = [kpi_tile(k.Metric, k.Caption, ORANGE if k.Metric in red_flags else BLUE) for k in pd.read_csv(SRC / "kpis.csv").itertuples()]
    # Fraud overview
    out.append(line("Fraud rate by week", "FW", "Fraud rate by week (days 103-116 are left out, last week has 5 days)", "Week", "Fraud Rate", ORANGE))
    seg = bar("Fraud rate by segment", "FS", "Fraud rate by segment (pick a type)", "Segment", "Fraud Rate", ORANGE, tips=["Payments"])
    seg.filter_members("Segment Type", ["Product"])
    out.append(seg)
    out.append(by_series("Fraud by amount", "FA", "Bar", "Small payments: most frauds. Large: most of the loss (Rs)", "Amount Band", "Measure",
                         "Share", {"Number of frauds": GREY, "Fraud value": ORANGE}, side_by_side=True))
    out.append(bar("After first fraud", "AF", "Fraud rate on payments after a customer's first fraud", "Time After First Fraud", "Fraud Rate", ORANGE, order=None))
    # Model and policy
    out.append(bar("PR-AUC by method", "MC", "How well each method ranks fraud (PR-AUC)", "Method", "PR AUC", highlight="Is Model"))
    out.append(bar("Cost by policy", "PC", "Simulated cost, Rs lakh over 30 days (lower is better)", "Policy", "Simulated Cost Rs Lakh", highlight="Is Recommended", order="ASC"))
    out.append(bar("Interruption by policy", "PC", "Genuine payments interrupted (target: at most 2%)", "Policy", "Genuine Interrupted", highlight="Is Recommended", order="ASC"))
    out.append(bar("PR-AUC by customer group", "MG", "Does the model work on every group? (PR-AUC)", "Customer Group", "PR AUC"))
    s = Sheet("Targets", "TG", "Text", "Targets set before the test")
    status = s.f("Status")
    s.rows = [s.f("Target"), s.f("Result")]
    s.encodings += [("text", status), ("color", status)]
    s.colors[status] = {"Met": BLUE, "MISSED": ORANGE}
    out.append(s)
    # Review operations
    out.append(line("Alert rate by week", "WA", "Payments flagged each week after training", "Week", "Alert Rate"))
    out.append(by_series("Interruption by week", "WI", "Line", "Genuine payments interrupted each week, against the 2% limit", "Week", "Series", "Rate",
                         {"Genuine payments interrupted": ORANGE, "2% limit": "#666666"}))
    out.append(by_series("Outcome by action", "AO", "Bar", "What the flagged payments turned out to be", "Action", "Outcome", "Share Of Action",
                         {"Fraud": ORANGE, "Genuine": GREY}, side_by_side=True))
    out.append(bar("Main reasons", "TR", "Main reason for the flag (share of flagged payments)", "Reason", "Share As Main Reason"))
    out.append(bar("Weekly reset", "WR", "What if the cut-off were reset weekly? Interruption stays above 2%", "Cut-off", "Genuine Interrupted", order=None))
    return out


def build_dashboards():
    tiles = list(pd.read_csv(SRC / "kpis.csv").Metric)
    ref = lambda ds, field: f"[{DS_NAME[ds]}].[none:{field}:nk]"

    def start(name, title, subtitle, first):
        d = Dash(name, title, subtitle)
        for i, m in enumerate(tiles[first:first + 4]):
            d.sheet(f"KPI {m}", 12 + i * 338, 68, 328, 84, title=False)
        return d

    A = start("Fraud overview", "Fraud overview: 3.4% of payments are fraud, worth Rs 19 crore",
              "Zuvopay is fictional. Real Vesta e-commerce payments (IEEE-CIS), days 1-138, converted at Rs 90 per US dollar", 0)
    A.sheet("Fraud rate by week", 12, 160, 666, 280)
    A.filt("Fraud rate by segment", ref("FS", "Segment Type"), 688, 160, 300, 50, mode="dropdown")
    A.sheet("Fraud rate by segment", 688, 212, 666, 228)
    A.sheet("Fraud by amount", 12, 450, 666, 280)
    A.legend("Fraud by amount", ref("FA", "Measure"), 12, 732, 666, 28)
    A.sheet("After first fraud", 688, 450, 666, 230)
    A.text("Vesta also labels later linked payments as fraud, so part of this pattern comes from the labelling.", 688, 684, 666, 40, 9, False, TEXT2)

    B = start("Model and policy performance", "Model and policy: 42% lower simulated cost than rules, but one target missed",
              "Final test, days 153-182, 85,430 payments, scored once. Costs are placeholder assumptions, so savings are simulated", 4)
    B.sheet("PR-AUC by method", 12, 160, 666, 214)
    B.sheet("Cost by policy", 688, 160, 666, 214)
    B.sheet("Targets", 12, 382, 666, 150)
    B.sheet("PR-AUC by customer group", 12, 540, 666, 220)
    B.sheet("Interruption by policy", 688, 382, 666, 378)

    C = start("Review operations", "Review operations: 4.9% of payments flagged, interruptions above the limit",
              "Batch simulation on past data. Tiles and outcomes: final test. Weekly charts: days 103-182, last week has 3 days", 8)
    C.sheet("Alert rate by week", 12, 160, 666, 260)
    C.sheet("Interruption by week", 688, 160, 666, 236)
    C.legend("Interruption by week", ref("WI", "Series"), 688, 396, 666, 26)
    C.sheet("Outcome by action", 12, 430, 440, 300)
    C.legend("Outcome by action", ref("AO", "Outcome"), 12, 732, 440, 28)
    C.sheet("Main reasons", 462, 430, 450, 330)
    C.sheet("Weekly reset", 922, 430, 432, 230)
    C.text("Designed after the 2% miss was seen. Not a headline result.", 922, 664, 432, 40, 9, False, TEXT2)
    return [A, B, C]


def zone_px(x, y, w, h):
    return (f"x='{round(x / W * 100000)}' y='{round(y / H * 100000)}' "
            f"w='{round(w / W * 100000)}' h='{round(h / H * 100000)}'")


class Dash:
    def __init__(self, name, title, subtitle):
        self.name, self.zones, self.zid, self.sheet_names = name, [], 10, []
        self.text(title, 12, 8, W - 24, 34, 17, True)
        self.text(subtitle, 12, 42, W - 24, 22, 10, False, TEXT2)

    def _id(self):
        self.zid += 1
        return self.zid

    def text(self, txt, x, y, w, h, size=10, bold=False, color="#1a1a1a"):
        b = " bold='true'" if bold else ""
        self.zones.append(f"<zone {zone_px(x, y, w, h)} id='{self._id()}' type-v2='text'><formatted-text>"
                          f"<run{b} fontcolor={a(color)} fontsize='{size}'>{escape(txt)}</run></formatted-text></zone>")

    def sheet(self, name, x, y, w, h, title=True):
        self.sheet_names.append(name)
        self.zones.append(f"<zone {zone_px(x, y, w, h)} id='{self._id()}' name={a(name)} show-title={a(str(title).lower())} />")

    def filt(self, sheet, ref, x, y, w, h, mode="checkdropdown"):
        self.zones.append(f"<zone {zone_px(x, y, w, h)} id='{self._id()}' mode={a(mode)} name={a(sheet)} param={a(ref)} "
                          "type-v2='filter' values='relevant' />")

    def legend(self, sheet, ref, x, y, w, h):
        self.zones.append(f"<zone {zone_px(x, y, w, h)} id='{self._id()}' leg-item-layout='horz' name={a(sheet)} "
                          f"pane-specification-id='0' param={a(ref)} show-title='false' type-v2='color' />")

    def xml(self):
        inner = "".join(f"          {z}\n" for z in self.zones)
        return (f"    <dashboard name={a(self.name)}>\n"
                f"      <style />\n      <size maxheight='{H}' maxwidth='{W}' minheight='{H}' minwidth='{W}' />\n      <datasources />\n"
                f"      <zones>\n        <zone h='100000' id='1' type-v2='layout-basic' w='100000' x='0' y='0'>\n{inner}"
                f"        </zone>\n      </zones>\n    </dashboard>\n")


CARDS = ("      <cards>\n        <edge name='left'>\n          <strip size='160'>\n"
         "            <card type='pages' />\n            <card type='filters' />\n            <card type='marks' />\n"
         "          </strip>\n        </edge>\n        <edge name='top'>\n          <strip size='2147483647'>\n"
         "            <card type='columns' />\n          </strip>\n          <strip size='2147483647'>\n"
         "            <card type='rows' />\n          </strip>\n          <strip size='31'>\n"
         "            <card type='title' />\n          </strip>\n        </edge>\n      </cards>\n")


def viewpoints_xml(d):
    vps = "".join(f"        <viewpoint name={a(n)}>\n          <zoom type='entire-view' />\n        </viewpoint>\n" for n in d.sheet_names)
    return f"      <viewpoints>\n{vps}      </viewpoints>\n"


def windows_xml(sheets, dashes):
    out = ["  <windows source-height='30'>\n"]
    for d in dashes:
        mx = " maximized='true'" if d is dashes[0] else ""
        out.append(f"    <window class='dashboard'{mx} name={a(d.name)}>\n"
                   + viewpoints_xml(d) + "      <active id='-1' />\n"
                   "      <device-preview>\n        <device name='iPad' type='Tablet' />\n      </device-preview>\n"
                   "    </window>\n")
    for s in sheets:
        out.append(f"    <window class='worksheet' hidden='true' name={a(s.name)}>\n" + CARDS + "    </window>\n")
    out.append("  </windows>\n")
    return "".join(out)


def workbook_xml():
    SHEETS[:] = build_sheets()
    dashes = build_dashboards()
    return ("<?xml version='1.0' encoding='utf-8' ?>\n\n"
            "<workbook locale='en_US' source-build='2026.3.2' source-platform='mac' version='18.1' "
            "xmlns:user='http://www.tableausoftware.com/xml/user'>\n"
            "  <preferences>\n    <preference name='ui.encoding.shelf.height' value='24' />\n"
            "    <preference name='ui.shelf.height' value='26' />\n  </preferences>\n"
            "  <style-theme name='smooth' />\n"
            "  <datasources>\n" + "".join(datasource_xml(k) for k in DATASOURCES) + "  </datasources>\n"
            "  <worksheets>\n" + "".join(s.xml() for s in SHEETS) + "  </worksheets>\n"
            "  <dashboards>\n" + "".join(d.xml() for d in dashes) + "  </dashboards>\n"
            + windows_xml(SHEETS, dashes) + "</workbook>\n")


def hyper_name(ds):
    return DATASOURCES[ds][1].replace(".csv", ".hyper")


def extract_xml(ds):
    db = f"{PACKED_EXTRACT_DIR}/{hyper_name(ds)}"
    rows = ROW_COUNTS.get(ds, 0)
    return ("      <extract count='-1' enabled='true' units='records'>\n"
            f"        <connection access_mode='readonly' author-locale='en_US' class='hyper' dbname={a(db)} "
            "default-settings='yes' schema='Extract' sslmode='' tablename='Extract' "
            "update-time='12/23/2026 12:00:00 PM' username='tableau_internal_user'>\n"
            "          <relation name='Extract' table='[Extract].[Extract]' type='table' />\n"
            "          <refresh>\n            <refresh-event add-from-file-path='' increment-value='%null%' "
            f"refresh-type='create' rows-inserted='{rows}' timestamp-start='2026-12-23 12:00:00.000' />\n"
            "          </refresh>\n        </connection>\n      </extract>\n")


def build_extracts(folder):
    """Tableau Public only opens workbooks with extracts: one .hyper file per CSV."""
    from tableauhyperapi import (Connection, CreateMode, HyperProcess, SqlType, TableDefinition, TableName,
                                 Telemetry, escape_string_literal)
    types = {"integer": SqlType.big_int, "real": SqlType.double, "string": SqlType.text}
    with HyperProcess(Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_dir": str(folder)}) as hyper:
        for ds, spec in DATASOURCES.items():
            table = TableDefinition(TableName("Extract", "Extract"), [TableDefinition.Column(c, types[t]()) for c, t in COLUMNS[ds]])
            with Connection(hyper.endpoint, str(folder / hyper_name(ds)), CreateMode.CREATE_AND_REPLACE) as con:
                con.catalog.create_schema("Extract")
                con.catalog.create_table(table)
                ROW_COUNTS[ds] = con.execute_command(
                    f"COPY {table.table_name} FROM {escape_string_literal(str(SRC / spec[1]))} WITH (format csv, header true, null '')")


def main():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        build_extracts(folder)
        with zipfile.ZipFile(TWBX, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(TWBX.stem + ".twb", workbook_xml())
            for ds, spec in DATASOURCES.items():
                z.write(SRC / spec[1], f"{PACKED_DIR}/{spec[1]}")
                z.write(folder / hyper_name(ds), f"{PACKED_EXTRACT_DIR}/{hyper_name(ds)}")
    print(f"wrote {TWBX.name} ({TWBX.stat().st_size / 1e3:.0f} KB)")


if __name__ == "__main__":
    main()
