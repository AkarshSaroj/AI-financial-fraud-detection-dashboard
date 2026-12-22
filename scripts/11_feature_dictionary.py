"""Write outputs/feature_dictionary.md from the files saved by the feature and training scripts.

    .venv/bin/python scripts/11_feature_dictionary.py
"""

import json

import pandas as pd

from _common import OUTPUTS

MODEL_DIR = OUTPUTS / "model"
info = json.loads((MODEL_DIR / "feature_groups.json").read_text())
gain = pd.read_csv(MODEL_DIR / "feature_importance.csv").set_index("feature")["gain_share"]
table = pd.read_csv(MODEL_DIR / "feature_stability.csv")
table["note"] = table["feature"].map(lambda c: info[c]["note"])
table["gain"] = table["feature"].map(gain)

lines = ["# Feature dictionary", "",
         "Every feature uses only the payment itself and strictly earlier payments. Fraud labels and the customer ID are never",
         "features. *Late-train AUC* tests one feature alone: learned on days 1-40, measured on days 62-102 (0.5 = guessing).",
         "Features at 0.505 or below were dropped. *Importance* is the share of the model's total gain.", "",
         "Vesta calculated the C, D, V, M and id fields. We assume they were known at payment time, but cannot check this.", ""]
for group, rows in table.groupby("group", sort=False):
    share = rows["gain"].sum()
    lines += [f"## {group.capitalize()}", "", f"{int(rows.kept.sum())} of {len(rows)} kept, {share:.1%} of importance.", ""]
    if group == "V columns":        # 139 rows with the same description: list the names only
        lines += ["Vesta's own engineered features, meaning masked. One was kept from each cluster of similar columns.", "",
                  "Used: " + ", ".join(rows.loc[rows.kept, "feature"]), ""]
        continue
    lines += ["| Feature | Meaning | Late-train AUC | Importance |", "|---|---|---:|---:|"]
    lines += [f"| {r.feature} | {r.note} | {r.auc_late_train:.3f} | {f'{r.gain:.1%}' if r.kept else 'dropped'} |"
              for r in rows.sort_values("gain", ascending=False).itertuples()]
    lines.append("")
(OUTPUTS / "feature_dictionary.md").write_text("\n".join(lines))
print("saved", len(table), "features")
