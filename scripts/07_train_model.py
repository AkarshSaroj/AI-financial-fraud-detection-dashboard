"""Choose features and settings, train LightGBM, and calibrate it. The final test period is not loaded.

1. Drop features whose signal does not last from early train (days 1-40) to late train (days 62-102).
2. Compare a few settings on three time-ordered folds inside train.
3. Check what each feature group adds (same folds).
4. Train on the full train period. Validation decides when to stop and calibrates the probabilities.

The model file is 19 MB, so it stays in data/processed (not in git). Its fingerprint is saved by 08_set_policy.py.

    .venv/bin/python scripts/07_train_model.py        (about 1 hour 20 minutes)
"""

import json

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from _common import OUTPUTS, PROCESSED, load_config
from _metrics import evaluate

MODEL_DIR = OUTPUTS / "model"
limits = load_config()["limits"]
info = json.loads((MODEL_DIR / "feature_groups.json").read_text())
data = pd.read_parquet(PROCESSED / "features.parquet", filters=[("split", "in", ["train", "validation"])])
train, val = (data[data["split"] == s].reset_index(drop=True) for s in ("train", "validation"))
del data

# No class weights: they would distort the probabilities, and the decision step needs real ones.
BASE = {"objective": "binary", "metric": "average_precision", "learning_rate": 0.05, "bagging_fraction": 0.8,
        "bagging_freq": 1, "cat_smooth": 50, "min_data_per_group": 100, "seed": 42, "verbosity": -1, "num_threads": 8}


def fit(d_fit, d_stop, features, params, rounds=2000):
    fit_set = lgb.Dataset(d_fit[features], d_fit["isFraud"], free_raw_data=False)
    stop_set = lgb.Dataset(d_stop[features], d_stop["isFraud"], reference=fit_set)
    return lgb.train({**BASE, **params}, fit_set, rounds, valid_sets=[stop_set],
                     callbacks=[lgb.early_stopping(100, verbose=False)])


# 1. Does each feature's signal last? ------------------------------------------------------------------------
early, late = train[train["day"] <= 40], train[train["day"] >= 62]
rows = []
for c in info:
    small = lgb.train({**BASE, "num_leaves": 7, "min_data_in_leaf": 500, "learning_rate": 0.1, "metric": "auc"},
                      lgb.Dataset(early[[c]], early["isFraud"]), 30)
    rows.append((c, info[c]["group"], roc_auc_score(early["isFraud"], small.predict(early[[c]])),
                 roc_auc_score(late["isFraud"], small.predict(late[[c]]))))
stability = pd.DataFrame(rows, columns=["feature", "group", "auc_early_train", "auc_late_train"])
stability["kept"] = stability["auc_late_train"] > 0.505       # at or below 0.5 = no better than guessing later on
stability.round(4).to_csv(MODEL_DIR / "feature_stability.csv", index=False)
features = stability.loc[stability["kept"], "feature"].tolist()
print(f"1. Kept {len(features)} of {len(info)} features. Dropped: {stability.loc[~stability.kept, 'feature'].tolist()}", flush=True)

# 2. Settings, on time-ordered folds with a 7-day gap ------------------------------------------------------------
FOLDS = [((1, 52), (60, 73)), ((1, 66), (74, 87)), ((1, 80), (88, 102))]


def fold_scores(features, params, first_day=1):
    scores, trees = [], []
    for (_, end), (start, stop) in FOLDS:
        a = train[train["day"].between(first_day, end)]
        b = train[train["day"].between(start, stop)]
        m = fit(a, b, features, params)
        scores.append(average_precision_score(b["isFraud"], m.predict(b[features])))
        trees.append(m.best_iteration)
    return scores, trees


SETTINGS = {
    "small trees": {"num_leaves": 31, "min_data_in_leaf": 100, "feature_fraction": 0.5, "lambda_l2": 1},
    "medium trees": {"num_leaves": 95, "min_data_in_leaf": 100, "feature_fraction": 0.5, "lambda_l2": 1},
    "medium, fewer features": {"num_leaves": 95, "min_data_in_leaf": 100, "feature_fraction": 0.25, "lambda_l2": 5},
    "large trees": {"num_leaves": 255, "min_data_in_leaf": 100, "feature_fraction": 0.25, "lambda_l2": 5},
    "large, cautious": {"num_leaves": 255, "min_data_in_leaf": 300, "feature_fraction": 0.25, "lambda_l2": 20},
}
rows = []
for name, params in SETTINGS.items():
    scores, trees = fold_scores(features, params)
    rows.append({"settings": name, "mean_pr_auc": np.mean(scores), **{f"fold_{i+1}": s for i, s in enumerate(scores)},
                 "trees": int(np.mean(trees))})
    print("2.", name, np.round(scores, 4), trees, flush=True)
tuning = pd.DataFrame(rows).sort_values("mean_pr_auc", ascending=False)
tuning.round(4).to_csv(MODEL_DIR / "tuning.csv", index=False)
best = SETTINGS[tuning.iloc[0]["settings"]]
full = tuning.iloc[0]["mean_pr_auc"]

# 3. What does each group add? Early stopping uses the scored fold, so these are slightly generous, equally for all. ---
rows = [{"features": "all kept features", "count": len(features), "mean_pr_auc": full, "change": 0.0}]
group_of = {c: info[c]["group"] for c in features}
SETS = {"only amount, time, product, card, email": [c for c in features if group_of[c] in ("amount", "time", "product and card", "email")]}
for g in ("V columns", "C counts", "D gaps", "identity", "customer history", "card history", "first seen",
          "match flags", "frequency", "missing values"):
    SETS[f"without {g}"] = [c for c in features if group_of[c] != g]
SETS["without customer history, card history and first seen"] = [
    c for c in features if group_of[c] not in ("customer history", "card history", "first seen")]
for name, cols in SETS.items():
    s = np.mean(fold_scores(cols, best)[0])
    rows.append({"features": name, "count": len(cols), "mean_pr_auc": s, "change": s - full})
    print("3.", name, round(s, 4), round(s - full, 4), flush=True)
s = np.mean(fold_scores(features, best, first_day=31)[0])
rows.append({"features": "all kept features, without the first 30 days", "count": len(features), "mean_pr_auc": s, "change": s - full})
print("3. without first 30 days", round(s, 4), flush=True)
pd.DataFrame(rows).round(4).to_csv(MODEL_DIR / "ablation.csv", index=False)

# 4. Final model and calibration -------------------------------------------------------------------------------------------
final = {**best, "learning_rate": 0.02}
model = fit(train, val, features, final, rounds=6000)
raw = np.clip(model.predict(val[features]), 1e-6, 1 - 1e-6)
logit = np.log(raw / (1 - raw))
platt = LogisticRegression(alpha=1e-6).fit(logit.reshape(-1, 1), val["isFraud"])
slope, intercept = float(platt.coef_[0, 0]), float(platt.intercept_[0])
prob = 1 / (1 + np.exp(-(slope * logit + intercept)))

model.save_model(PROCESSED / "lightgbm.txt", num_iteration=model.best_iteration)
(MODEL_DIR / "model_card.json").write_text(json.dumps({
    "features": features, "parameters": {**BASE, **final}, "trees": model.best_iteration,
    "calibration": {"slope": slope, "intercept": intercept}}, indent=1))
pd.DataFrame({"feature": features, "group": [group_of[c] for c in features],
              "gain_share": model.feature_importance("gain") / model.feature_importance("gain").sum()}
             ).sort_values("gain_share", ascending=False).round(5).to_csv(MODEL_DIR / "feature_importance.csv", index=False)
result = evaluate(val, prob, limits["review_capacity_share"], limits["genuine_interruption_cap"], prob * val["amount_inr"])
pd.Series(result).round(4).to_csv(MODEL_DIR / "model_validation.csv", header=["LightGBM"], index_label="measure")
print(f"4. {model.best_iteration} trees, calibration slope {slope:.3f}, intercept {intercept:.3f}, "
      f"mean raw {raw.mean():.4f} vs actual {val.isFraud.mean():.4f}")
print(pd.Series(result).round(4).to_string())
