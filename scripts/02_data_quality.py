"""Data quality checks on the IEEE-CIS data. Saves small summary tables to outputs/data_quality/.

Labels from the final test period are only counted (to size the split), never analysed.

    .venv/bin/python scripts/02_data_quality.py
"""

import numpy as np
import pandas as pd

from _common import OUTPUTS, connect, load_config

OUT = OUTPUTS / "data_quality"
OUT.mkdir(parents=True, exist_ok=True)
LAST_DAY_SEEN = load_config()["time_split"]["validation"][1]   # labels after this day stay unlooked at
con = connect()


def save(name, df):
    df.to_csv(OUT / f"{name}.csv", index=False)
    print(f"\n== {name}\n{df.head(25).to_string(index=False)}")


ADDED = ["has_identity", "day", "relative_hour", "amount_inr", "week", "month",
         "account_start_day", "id_method", "customer_id", "split"]
df = con.sql("SELECT * FROM transactions").df()
raw_cols = [c for c in df.columns if c not in ADDED]
features = [c for c in raw_cols if c not in ("TransactionID", "isFraud", "TransactionDT")]

# 1. Duplicates ---------------------------------------------------------------------------------
no_id = ", ".join(f'"{c}"' for c in raw_cols if c != "TransactionID")
save("duplicates", con.sql(f"""
    SELECT 'Repeated TransactionID' AS check_name, count(*) - count(DISTINCT TransactionID) AS extra_rows FROM transactions
    UNION ALL
    SELECT 'Rows identical in every column except TransactionID',
           (SELECT count(*) FROM transactions) - (SELECT count(*) FROM (SELECT DISTINCT {no_id} FROM transactions))
    UNION ALL
    SELECT 'Same customer ID, product and amount within 60 seconds', count(*) FROM (
        SELECT TransactionDT - lag(TransactionDT) OVER (
                   PARTITION BY customer_id, ProductCD, TransactionAmt ORDER BY TransactionDT, TransactionID) AS seconds
        FROM transactions) WHERE seconds <= 60
""").df())

# 2. Missing values by column group ---------------------------------------------------------------
def group_of(col):
    if col.startswith("card"): return "card1-card6"
    if col.startswith("addr"): return "addr1-addr2"
    if col.startswith("dist"): return "dist1-dist2"
    if col.endswith("emaildomain"): return "email domains"
    if col.startswith("id_") or col.startswith("Device"): return "identity (id_*, Device*)"
    if col[0] in "CDMV" and col[1:].isdigit(): return f"{col[0]} columns"
    return "amount, product"

missing = df[features].isna().mean()
miss = pd.DataFrame({"column": missing.index, "missing": missing.values})
miss["column_group"] = miss["column"].map(group_of)
save("missing_by_group", miss.groupby("column_group", sort=False)["missing"].agg(
    columns="size", min_missing="min", median_missing="median", max_missing="max",
    columns_over_90pct=lambda s: int((s > .9).sum())).reset_index().round(4))
key = ["card2", "addr1", "dist1", "dist2", "P_emaildomain", "R_emaildomain", "D1", "D2", "DeviceType", "DeviceInfo"]
save("missing_key_columns", miss[miss["column"].isin(key)].round(4))

# 3. Amounts ----------------------------------------------------------------------------------------
save("amounts", con.sql(f"""
    SELECT count(*) FILTER (TransactionAmt <= 0) AS zero_or_negative,
           min(TransactionAmt) AS min_usd, median(TransactionAmt) AS median_usd,
           quantile_cont(TransactionAmt, 0.99) AS p99_usd, quantile_cont(TransactionAmt, 0.999) AS p999_usd,
           max(TransactionAmt) AS max_usd, count(*) FILTER (TransactionAmt > 5000) AS over_5000_usd
    FROM transactions""").df().round(2))
save("amount_decimals", con.sql("""
    SELECT ProductCD, count(*) AS transactions,
           round(avg(CAST(abs(TransactionAmt * 100 - round(TransactionAmt * 100)) > 0.001 AS INT)), 4) AS over_2_decimals,
           round(avg(CAST(addr1 IS NULL AS INT)), 4) AS address_missing
    FROM transactions GROUP BY ALL ORDER BY transactions DESC""").df())

# 4. Constant and near-identical columns --------------------------------------------------------------
top_share = {c: df[c].value_counts(normalize=True).iloc[0] for c in features}
save("near_constant_columns", pd.DataFrame(
    [(c, round(s, 5), int(df[c].nunique())) for c, s in top_share.items() if s > .99],
    columns=["column", "top_value_share_of_non_missing", "distinct_values"]
).sort_values("top_value_share_of_non_missing", ascending=False))

# Near-identical columns must be missing on the same rows, so only compare columns within such groups.
numeric = [c for c in features if pd.api.types.is_float_dtype(df[c])]
patterns = {}
for c in numeric:
    patterns.setdefault(df[c].isna().to_numpy().tobytes(), []).append(c)
pairs = []
for cols in patterns.values():
    if len(cols) > 1:
        with np.errstate(invalid="ignore", divide="ignore"):
            corr = np.corrcoef(df[cols].dropna().to_numpy(), rowvar=False)
        pairs += [(a, b, corr[i, j]) for i, a in enumerate(cols) for j, b in enumerate(cols)
                  if i < j and corr[i, j] > .99]
pairs = pd.DataFrame(pairs, columns=["column_a", "column_b", "correlation"]).sort_values("correlation", ascending=False)
save("near_identical_columns", pairs.round(5))
print(f"{len(patterns)} missing-value patterns across {len(numeric)} numeric columns")

# 5. Drift between the two Kaggle files (PSI: <0.1 small, 0.1-0.25 moderate, >0.25 large) -------------
test = con.sql("SELECT * FROM kaggle_test").df()

def psi(a, b):
    """Population stability index. Missing counts as its own bucket."""
    if pd.api.types.is_float_dtype(a) or pd.api.types.is_integer_dtype(a):
        edges = np.unique(a.dropna().quantile(np.linspace(0, 1, 11)).to_numpy())
        # Bucket 0..k from the deciles of the labelled file; 'side' keeps repeated values together.
        a, b = (pd.Series(np.searchsorted(edges, s, side="right")).where(s.notna().to_numpy(), -1) for s in (a, b))
    else:
        top = a.value_counts().index[:20]
        a, b = (s.astype("object").where(s.isin(top) | s.isna(), "other") for s in (a, b))
    pa, pb = (s.value_counts(normalize=True, dropna=False) for s in (a, b))
    pa, pb = pa.align(pb, fill_value=0)
    pa, pb = pa.clip(lower=1e-4), pb.clip(lower=1e-4)
    return float(((pb - pa) * np.log(pb / pa)).sum())

drift = pd.DataFrame([(c, group_of(c), psi(df[c], test[c]), df[c].isna().mean(), test[c].isna().mean())
                      for c in features],
                     columns=["column", "column_group", "psi", "missing_labelled", "missing_kaggle_test"])
save("drift", drift.sort_values("psi", ascending=False).round(4))
print("large:", (drift.psi > .25).sum(), "moderate:", drift.psi.between(.1, .25).sum(), "small:", (drift.psi < .1).sum())
del test

# The largest drift is in how often columns are missing, so follow a few of them over time.
save("missing_by_month", con.sql("""
    SELECT month AS relative_month, round(100 * avg(CAST(D15 IS NULL AS INT)), 1) AS d15_missing_pct,
           round(100 * avg(CAST(D11 IS NULL AS INT)), 1) AS d11_missing_pct,
           round(100 * avg(CAST(V80 IS NULL AS INT)), 1) AS v80_missing_pct,
           round(100 * avg(CAST(V17 IS NULL AS INT)), 1) AS v17_missing_pct,
           round(100 * avg(CAST(has_identity AS INT)), 1) AS has_identity_pct
    FROM transactions GROUP BY month ORDER BY month""").df())

# 6. Fraud rate by relative month and by split -----------------------------------------------------------
save("fraud_by_month", con.sql(f"""
    SELECT month AS relative_month, min(day) AS first_day, max(day) AS last_day, count(*) AS transactions,
           sum(isFraud) AS fraud, round(100 * avg(isFraud), 2) AS fraud_rate_pct
    FROM transactions WHERE day <= {LAST_DAY_SEEN} GROUP BY month ORDER BY month""").df())
save("split", con.sql("""
    SELECT split, min(day) AS first_day, max(day) AS last_day, count(DISTINCT day) AS days,
           count(*) AS transactions, sum(isFraud) AS fraud, round(100 * avg(isFraud), 2) AS fraud_rate_pct
    FROM transactions GROUP BY split ORDER BY first_day""").df())

# 7. Customer ID -------------------------------------------------------------------------------------------
save("customer_id_quality", con.sql("""
    WITH ids AS (
        SELECT customer_id, any_value(id_method) AS id_method, count(*) AS n,
               count(DISTINCT card2) AS card2, count(DISTINCT card5) AS card5, count(DISTINCT card6) AS card6,
               count(DISTINCT P_emaildomain) AS p_email, count(DISTINCT R_emaildomain) AS r_email,
               count(DISTINCT DeviceInfo) AS device
        FROM transactions GROUP BY customer_id)
    SELECT id_method, count(*) AS ids, sum(n) AS transactions, max(n) AS largest_id,
           round(100 * avg(CAST(n = 1 AS INT)), 1) AS pct_ids_single,
           round(100.0 * sum(n) FILTER (n = 1) / sum(n), 1) AS pct_transactions_single,
           -- among IDs with 2+ transactions: how many show at most one distinct value?
           round(100 * avg(CAST(card2 <= 1 AS INT)) FILTER (n > 1), 1) AS one_card2,
           round(100 * avg(CAST(card5 <= 1 AS INT)) FILTER (n > 1), 1) AS one_card5,
           round(100 * avg(CAST(card6 <= 1 AS INT)) FILTER (n > 1), 1) AS one_card6,
           round(100 * avg(CAST(p_email <= 1 AS INT)) FILTER (n > 1), 1) AS one_purchaser_email,
           round(100 * avg(CAST(r_email <= 1 AS INT)) FILTER (n > 1), 1) AS one_recipient_email
    FROM ids GROUP BY id_method ORDER BY transactions DESC""").df())
save("customer_id_sizes", con.sql("""
    WITH ids AS (SELECT customer_id, count(*) AS n FROM transactions GROUP BY customer_id)
    SELECT CASE WHEN n = 1 THEN '1' WHEN n = 2 THEN '2' WHEN n <= 5 THEN '3-5' WHEN n <= 10 THEN '6-10'
                WHEN n <= 50 THEN '11-50' ELSE 'over 50' END AS transactions_per_id,
           count(*) AS ids, sum(n) AS transactions
    FROM ids GROUP BY 1 ORDER BY min(n)""").df())
save("customer_id_labels", con.sql(f"""
    WITH ids AS (
        SELECT any_value(id_method) AS id_method, count(*) AS n, sum(isFraud) AS fraud
        FROM transactions WHERE day <= {LAST_DAY_SEEN} GROUP BY customer_id HAVING count(*) > 1)
    SELECT id_method, count(*) AS ids_with_2plus,
           round(100 * avg(CAST(fraud IN (0, n) AS INT)), 2) AS pct_same_label,
           count(*) FILTER (fraud > 0) AS ids_with_fraud,
           round(100 * avg(CAST(fraud = n AS INT)) FILTER (fraud > 0), 1) AS pct_fraud_ids_all_fraud,
           round(100 * sum(fraud) / sum(n), 2) AS base_fraud_rate_pct,
           -- pick a fraud, then another transaction of the same ID: how often is that one fraud too?
           round(100 * sum(fraud * (fraud - 1.0) / (n - 1)) / sum(fraud), 1) AS pct_other_also_fraud
    FROM ids GROUP BY ROLLUP (id_method) ORDER BY ids_with_2plus DESC""").df())
save("seen_ids", con.sql("""
    WITH train_ids AS (
        SELECT customer_id, max(isFraud) AS had_fraud FROM transactions WHERE split = 'train' GROUP BY customer_id),
    later AS (
        SELECT t.split, t.customer_id, t.isFraud,
               CASE WHEN i.customer_id IS NULL THEN 'new ID'
                    WHEN i.had_fraud = 1 THEN 'seen in train, with fraud'
                    ELSE 'seen in train, no fraud' END AS id_status
        FROM transactions t LEFT JOIN train_ids i USING (customer_id)
        WHERE t.split IN ('validation', 'final_test')),
    counts AS (
        SELECT split, id_status, count(DISTINCT customer_id) AS ids, count(*) AS transactions, sum(isFraud) AS fraud
        FROM later GROUP BY split, id_status)
    SELECT *, round(100.0 * transactions / sum(transactions) OVER (PARTITION BY split), 1) AS pct_of_transactions
    FROM counts ORDER BY split DESC, transactions DESC""").df())
