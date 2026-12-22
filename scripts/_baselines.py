"""Four simple methods the model has to beat. Each one is fitted on the train period only."""

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def rule_flags(d):
    """Each rule comes from a finding in outputs/sql_insights.md."""
    new = d["D1"] <= 7
    credit, mobile = d["card6"] == "credit", d["DeviceType"] == "mobile"
    same_email = d["same_email_domain"] == 1
    night = d["relative_hour"].between(5, 10)
    return pd.DataFrame({
        "Product C on a credit card": (d["ProductCD"] == "C") & credit,                        # insight 5
        "Product C on another card": (d["ProductCD"] == "C") & ~credit,                        # insight 3
        "New account, credit card, Rs 25,000+": new & credit & (d["amount_inr"] >= 25000),     # insights 1, 4
        "New account": new,                                                                    # insight 1
        "Credit card, not product C": credit & (d["ProductCD"] != "C"),                        # insight 5
        "Relative hours 5-10": night,                                                          # insight 6
        "Relative hours 5-10, same email domain": night & same_email,                          # insights 6, 7
        "H or R on mobile, same email domain": d["ProductCD"].isin(["H", "R"]) & mobile & same_email,  # insight 7
        "Product S on mobile": (d["ProductCD"] == "S") & mobile,                               # insight 7
    })


class RulesScore:
    """Add up points. Points = train fraud rate of the rule / average fraud rate, rounded."""
    def fit(self, d, y):
        flags = rule_flags(d)
        self.table = pd.DataFrame({
            "flagged_pct": 100 * flags.mean(),
            "fraud_rate_pct": [100 * y[flags[c]].mean() for c in flags],
        })
        self.table["points"] = (self.table["fraud_rate_pct"] / (100 * y.mean())).round().astype(int)
        return self

    def score(self, d):
        return rule_flags(d).to_numpy() @ self.table["points"].to_numpy()


class OldMethod:
    """The first version of this project: Isolation Forest on the amount alone, same settings."""
    def fit(self, d, y=None):
        self.model = IsolationForest(n_estimators=100, contamination=0.05, random_state=42, n_jobs=-1)
        self.model.fit(d[["amount_inr"]].to_numpy())
        return self

    def score(self, d):
        return -self.model.score_samples(d[["amount_inr"]].to_numpy())


class ManyFeatureIsolationForest:
    """Isolation Forest on numeric features (no V columns). Finds unusual payments; does not use labels."""
    def fit(self, d, y=None):
        self.columns = [c for c in d.columns if c in self.allowed]
        self.median = d[self.columns].median()
        self.model = IsolationForest(n_estimators=200, max_samples=4096, random_state=42, n_jobs=-1)
        self.model.fit(d[self.columns].fillna(self.median).to_numpy())
        return self

    def __init__(self, allowed):
        self.allowed = set(allowed)

    def score(self, d):
        return -self.model.score_samples(d[self.columns].fillna(self.median).to_numpy())


class Logistic:
    """Logistic regression: logs for skewed numbers, average for missing values, one column per category."""
    def __init__(self, numeric, categorical):
        self.numeric, self.categorical = list(numeric), list(categorical)

    def prepare(self, d):
        x = d[self.numeric].astype("float32")
        x = np.sign(x) * np.log1p(x.abs())
        return np.hstack([x.fillna(self.middle).to_numpy(),
                          pd.get_dummies(d[self.categorical], dummy_na=True, dtype="float32").to_numpy()])

    def fit(self, d, y):
        x = d[self.numeric].astype("float32")
        self.middle = (np.sign(x) * np.log1p(x.abs())).median().fillna(0)
        self.model = make_pipeline(StandardScaler(), LogisticRegression(alpha=10, max_iter=1000))
        self.model.fit(self.prepare(d), y)
        return self

    def score(self, d):
        return self.model.predict_proba(self.prepare(d))[:, 1]
