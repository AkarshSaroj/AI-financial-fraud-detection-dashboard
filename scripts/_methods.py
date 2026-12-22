"""Load the frozen model and baselines, and score payments with them."""

import hashlib
import json

import joblib
import lightgbm as lgb
import numpy as np

from _common import OUTPUTS, PROCESSED

MODEL_DIR = OUTPUTS / "model"
LIGHTGBM, RULES, LOGISTIC = "LightGBM model", "Rules score", "Logistic regression"


def fingerprints():
    """A changed file gives a different fingerprint, so this proves which fitted models were used."""
    return {f: hashlib.sha256((PROCESSED / f).read_bytes()).hexdigest()
            for f in ("lightgbm.txt", "baselines.joblib", "calibrators.joblib")}


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def model_probability(df):
    card = json.loads((MODEL_DIR / "model_card.json").read_text())
    model = lgb.Booster(model_file=(PROCESSED / "lightgbm.txt").as_posix())
    raw = model.predict(df[card["features"]])
    return 1 / (1 + np.exp(-(card["calibration"]["slope"] * logit(raw) + card["calibration"]["intercept"])))


def all_scores(df):
    scores = {LIGHTGBM: model_probability(df)}
    for name, method in joblib.load(PROCESSED / "baselines.joblib").items():
        scores[name] = np.asarray(method.score(df), dtype=float)
    return scores
