"""Build the model features and save them to data/processed/features.parquet.

RULE: every feature uses only this transaction and STRICTLY EARLIER transactions. Fraud labels are never used,
because real fraud reports arrive weeks later. The customer ID is used to look up history, never as a feature.
Lookup tables and column choices are learned from the train period only.

    .venv/bin/python scripts/05_build_features.py
"""

import json

import numpy as np
import pandas as pd

from _common import OUTPUTS, PROCESSED, connect

MODEL_DIR = OUTPUTS / "model"
MODEL_DIR.mkdir(parents=True, exist_ok=True)
con = connect()

# 1. History features in SQL ------------------------------------------------------------------------
# "1 PRECEDING" in seconds means at least one second earlier, so the current row is never counted.

def history(key, name):
    """Counts, timing and amounts of earlier transactions with the same key (customer or card)."""
    past = f"PARTITION BY {key} ORDER BY TransactionDT RANGE BETWEEN"
    return f"""
        TransactionDT - lag(TransactionDT) OVER (PARTITION BY {key} ORDER BY TransactionDT, TransactionID)
                                                                              AS {name}_seconds_since_last,
        count(*) OVER ({past} 3600 PRECEDING AND 1 PRECEDING)                 AS {name}_count_1h,
        count(*) OVER ({past} 86400 PRECEDING AND 1 PRECEDING)                AS {name}_count_24h,
        count(*) OVER ({past} 604800 PRECEDING AND 1 PRECEDING)               AS {name}_count_7d,
        count(*) OVER ({past} 2592000 PRECEDING AND 1 PRECEDING)              AS {name}_count_30d,
        avg(TransactionAmt) OVER ({past} 2592000 PRECEDING AND 1 PRECEDING)         AS {name}_amount_mean_30d,
        stddev_samp(TransactionAmt) OVER ({past} 2592000 PRECEDING AND 1 PRECEDING) AS {name}_amount_std_30d"""


def first_seen(keys, name):
    """1 if this combination has not appeared before in the data."""
    return f"CAST(row_number() OVER (PARTITION BY {keys} ORDER BY TransactionDT, TransactionID) = 1 AS INT) AS {name}"


df = con.sql(f"""
    SELECT *,
        {history('customer_id', 'cust')},
        {history('card1', 'card')},
        count(*) OVER (PARTITION BY customer_id, TransactionAmt ORDER BY TransactionDT
                       RANGE BETWEEN 2592000 PRECEDING AND 1 PRECEDING)  AS cust_same_amount_30d,
        {first_seen('customer_id', 'first_seen_customer')},
        {first_seen('card1', 'first_seen_card')},
        {first_seen('card1, addr1', 'first_seen_card_address')},
        {first_seen('card1, P_emaildomain', 'first_seen_card_email')},
        {first_seen('customer_id, P_emaildomain', 'first_seen_customer_email')},
        CASE WHEN DeviceInfo IS NOT NULL THEN {first_seen('customer_id, DeviceInfo', 'x').rsplit(' AS ', 1)[0]} END
            AS first_seen_customer_device,
        coalesce(max(isFraud) OVER (PARTITION BY customer_id ORDER BY TransactionDT, TransactionID
                 ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS had_fraud_before   -- REPORTING ONLY
    FROM transactions
    ORDER BY TransactionDT, TransactionID""").df()
train = (df["split"] == "train").to_numpy()

KEEP_FOR_REPORTING = ["TransactionID", "customer_id", "split", "day", "isFraud", "amount_inr", "had_fraud_before"]
out = df[KEEP_FOR_REPORTING].copy()
new, groups, notes = {}, {}, {}


def add(group, name, values, note):
    new[name], groups[name], notes[name] = values, group, note


# 2. Amount and time ----------------------------------------------------------------------------------
amt = df["TransactionAmt"]
add("amount", "amount_log", np.log1p(amt), "Log of the amount in USD")
add("amount", "amount_cents", (amt * 100 % 100).round(1), "Cents part of the amount")
add("amount", "amount_over_2_decimals", ((amt * 100 - (amt * 100).round()).abs() > .001).astype(int),
    "1 if the amount has more than two decimals (may be converted currency)")
add("time", "relative_hour", df["relative_hour"], "Hour within the relative day (not clock time)")
add("time", "relative_weekday", (df["day"] - 1) % 7, "Position within a 7-day cycle (not a known weekday)")

# 3. Customer and card history ---------------------------------------------------------------------------
for who, label in [("cust", "estimated customer"), ("card", "card number (card1)")]:
    group = "customer history" if who == "cust" else "card history"
    add(group, f"{who}_seconds_since_last", df[f"{who}_seconds_since_last"], f"Seconds since the previous payment by this {label}")
    for w in ("1h", "24h", "7d", "30d"):
        add(group, f"{who}_count_{w}", df[f"{who}_count_{w}"], f"Earlier payments by this {label} in the last {w}")
    mean, std = df[f"{who}_amount_mean_30d"], df[f"{who}_amount_std_30d"]
    add(group, f"{who}_amount_mean_30d", mean, f"Average earlier amount of this {label}, last 30 days")
    add(group, f"{who}_amount_std_30d", std, f"Spread of earlier amounts of this {label}, last 30 days")
    add(group, f"{who}_amount_vs_mean", amt / mean, f"This amount divided by the {label}'s earlier average")
    add(group, f"{who}_amount_z", (amt - mean) / std.where(std > 0), f"How unusual this amount is for this {label}")
add("customer history", "cust_same_amount_30d", df["cust_same_amount_30d"], "Earlier payments of exactly this amount by the customer, 30 days")
for c in [c for c in df.columns if c.startswith("first_seen")]:
    add("first seen", c, df[c], f"1 if first time in the data: {c[11:].replace('_', ' + ')}")

# 4. Card, address, email, product, match flags ------------------------------------------------------------
CATEGORIES = {}
def add_category(group, name, values, note, top=25):
    """Keep the most common train values; everything else becomes 'other'. Missing stays missing."""
    values = values.astype("object")
    levels = sorted(set(values[train].dropna().astype(str).value_counts().index[:top]) - {"other"})
    CATEGORIES[name] = levels + ["other"]
    text = values.where(values.isna(), values.astype(str))
    text = text.where(text.isna() | text.isin(levels), "other")
    add(group, name, pd.Categorical(text, categories=CATEGORIES[name]), note)

add_category("product and card", "ProductCD", df["ProductCD"], "Product code (meaning not disclosed)")
add_category("product and card", "card4", df["card4"], "Card network")
add_category("product and card", "card6", df["card6"], "Card type")
for c in ("card2", "card3", "card5", "addr1", "addr2", "dist1", "dist2"):
    add("product and card", c, df[c], "Vesta card, address or distance field")
for c in ("P_emaildomain", "R_emaildomain"):
    add_category("email", c, df[c], "Purchaser email domain" if c[0] == "P" else "Recipient email domain")
same = (df["P_emaildomain"] == df["R_emaildomain"]).astype(float)
add("email", "same_email_domain", same.where(df["P_emaildomain"].notna() & df["R_emaildomain"].notna()),
    "1 if purchaser and recipient email domains match")
for i in range(1, 10):
    values = df[f"M{i}"]
    if i == 4:
        add_category("match flags", "M4", values, "Vesta match flag (M0, M1, M2)")
    else:
        add("match flags", f"M{i}", values.astype("object").map({True: 1, False: 0}).astype(float), "Vesta match flag, 1 = match")

# 5. Vesta counts (C) and day gaps (D) --------------------------------------------------------------------------
for i in range(1, 15):
    add("C counts", f"C{i}", df[f"C{i}"], "Vesta count, exact meaning masked")
# D columns are day gaps. (transaction day - D) would be a fixed date: a hidden customer ID that never repeats in
# later months. So the gaps are compared with account age (D1) instead, which stays comparable over time.
for i in range(1, 16):
    add("D gaps", f"D{i}", df[f"D{i}"], "Vesta gap in days" + (", behaves like account age" if i == 1 else ", exact meaning masked"))
    if i in (2, 4, 10, 11, 15):
        add("D gaps", f"D1_minus_D{i}", df["D1"] - df[f"D{i}"], f"Account age minus D{i}, in days")

# 6. Device and identity ---------------------------------------------------------------------------------------------
add("identity", "has_identity", df["has_identity"].astype(int), "1 if device and network data exists")
add_category("identity", "DeviceType", df["DeviceType"], "Mobile or desktop")
first_word = lambda s: s.str.lower().str.extract(r"^([a-z]+)")[0]
add_category("identity", "os_family", first_word(df["id_30"]), "Operating system, without version (versions drift)")
add_category("identity", "browser_family", df["id_31"].str.lower().str.extract(
    r"(chrome|safari|firefox|edge|ie|samsung|opera|android|google)")[0], "Browser, without version (versions drift)")
for i in range(1, 39):
    c = f"id_{i:02d}"
    if c in ("id_30", "id_31", "id_33"):
        continue
    if pd.api.types.is_float_dtype(df[c]):
        add("identity", c, df[c], "Vesta identity field, numeric")
    else:
        add_category("identity", c, df[c], "Vesta identity field, category")

# 7. How common is this value? Learned from train only; unseen values get 0 -----------------------------------------------
for c in ("card1", "addr1", "P_emaildomain", "R_emaildomain", "DeviceInfo", "id_33"):
    share = df.loc[train, c].value_counts() / train.sum()
    add("frequency", f"freq_{c}", df[c].map(share).astype(float).fillna(0).where(df[c].notna()),
        f"Share of train payments with this {c}")

# 8. Missing values ------------------------------------------------------------------------------------------------------------
for prefix in ("D", "M", "V"):
    cols = [c for c in df.columns if c[0] == prefix and c[1:].isdigit()]
    add("missing values", f"missing_{prefix}", df[cols].isna().sum(axis=1), f"Number of missing {prefix} columns")
for c in ("addr1", "P_emaildomain", "R_emaildomain", "dist1"):
    add("missing values", f"missing_{c}", df[c].isna().astype(int), f"1 if {c} is missing")

# 9. V columns: 339 columns, many near copies. Within each group that is missing on the same train rows,
#    keep one column from every cluster with correlation above 0.75 (the one with most distinct values).
v_cols = [f"V{i}" for i in range(1, 340)]
vtrain = df.loc[train, v_cols]
patterns = {}
for c in v_cols:
    patterns.setdefault(vtrain[c].isna().to_numpy().tobytes(), []).append(c)
kept_v = []
for cols in patterns.values():
    filled = vtrain[cols].dropna()
    cols = sorted((c for c in cols if filled[c].nunique() > 1), key=lambda c: -filled[c].nunique())
    corr = np.abs(np.corrcoef(filled[cols].to_numpy(), rowvar=False)) if len(cols) > 1 else np.ones((1, 1))
    chosen = []
    for i in range(len(cols)):
        if all(corr[i, j] <= .75 for j in chosen):
            chosen.append(i)
    kept_v += [cols[i] for i in chosen]
for c in sorted(kept_v, key=lambda c: int(c[1:])):
    add("V columns", c, df[c], "Vesta engineered feature, meaning masked")
print(f"V columns: kept {len(kept_v)} of {len(v_cols)} ({len(patterns)} missing-value patterns)")

# Save ------------------------------------------------------------------------------------------------------------------------------
features = pd.DataFrame(new, index=df.index)
for c in features.columns:
    if not isinstance(features[c].dtype, pd.CategoricalDtype):
        features[c] = features[c].astype("float32").replace([np.inf, -np.inf], np.nan)
pd.concat([out, features], axis=1).to_parquet(PROCESSED / "features.parquet", index=False)
(MODEL_DIR / "feature_groups.json").write_text(json.dumps(
    {c: {"group": groups[c], "note": notes[c], "levels": CATEGORIES.get(c)} for c in features.columns}, indent=1))
print(f"{len(features):,} rows, {features.shape[1]} candidate features")
print(pd.Series(groups).value_counts().to_string())
