"""Fit the four baselines on train and compare them on validation. The final test period is not loaded.

    .venv/bin/python scripts/06_baselines.py
"""

import json

import joblib
import pandas as pd

from _baselines import Logistic, ManyFeatureIsolationForest, OldMethod, RulesScore
from _common import OUTPUTS, PROCESSED, load_config
from _metrics import evaluate

MODEL_DIR = OUTPUTS / "model"
limits = load_config()["limits"]
info = json.loads((MODEL_DIR / "feature_groups.json").read_text())
data = pd.read_parquet(PROCESSED / "features.parquet", filters=[("split", "in", ["train", "validation"])])
train, val = (data[data["split"] == s].reset_index(drop=True) for s in ("train", "validation"))

simple = [c for c in info if info[c]["group"] != "V columns"]
categorical = [c for c in simple if info[c]["levels"]]
numeric = [c for c in simple if not info[c]["levels"]]
unusual = [c for c in numeric if info[c]["group"] in
           ("amount", "customer history", "card history", "C counts", "D gaps", "missing values", "frequency")]

baselines = {
    "Rules score": RulesScore(),
    "Old v1 method (Isolation Forest, amount only)": OldMethod(),
    "Isolation Forest, many features": ManyFeatureIsolationForest(unusual),
    "Logistic regression": Logistic(numeric, categorical),
}
rows = {}
for name, method in baselines.items():
    method.fit(train, train["isFraud"])
    rows[name] = evaluate(val, method.score(val), limits["review_capacity_share"], limits["genuine_interruption_cap"])
    print(name, "fitted", flush=True)

rules = baselines["Rules score"].table.round(2)
rules.to_csv(MODEL_DIR / "rules_points.csv", index_label="rule")
print(rules.to_string())
result = pd.DataFrame(rows).T.round(4)
result.to_csv(MODEL_DIR / "baselines_validation.csv", index_label="method")
print(result.to_string())
joblib.dump(baselines, PROCESSED / "baselines.joblib")
