"""Build data/fraud.duckdb and Parquet files from the raw Kaggle CSVs.

Creates two tables with the same columns:
    transactions   the labelled file (train_*.csv), used for all analysis and modelling
    kaggle_test    the unlabelled file (test_*.csv), used ONLY for drift checks

    .venv/bin/python scripts/01_build_database.py
"""

from _common import PROCESSED, RAW, connect, load_config

cfg = load_config()
split_case = "CASE " + " ".join(
    f"WHEN day BETWEEN {first} AND {last} THEN '{name}'"
    for name, (first, last) in cfg["time_split"].items()) + " END"

PROCESSED.mkdir(parents=True, exist_ok=True)
con = connect(read_only=False)


def csv(name):
    return f"read_csv('{(RAW / name).as_posix()}', sample_size=-1)"


def build(table, prefix, labelled):
    # The test identity file calls its columns id-01, the train file id_01. Use id_01 everywhere.
    id_cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM {csv(prefix + '_identity.csv')}").fetchall()]
    identity = ", ".join(f'"{c}" AS {c.replace("-", "_")}' for c in id_cols)

    con.execute(f"""
        CREATE OR REPLACE TABLE {table} AS
        WITH identity AS (
            SELECT {identity} FROM {csv(prefix + '_identity.csv')}
        ),
        joined AS (
            SELECT t.*,
                   i.* EXCLUDE (TransactionID),
                   i.TransactionID IS NOT NULL                AS has_identity,
                   -- TransactionDT is seconds from an UNDISCLOSED start, so these are relative, not calendar
                   CAST(floor(TransactionDT / 86400) AS INT)            AS day,
                   CAST(floor(TransactionDT % 86400 / 3600) AS INT)     AS relative_hour,
                   TransactionAmt * {cfg['currency']['usd_inr']}        AS amount_inr
            FROM {csv(prefix + '_transaction.csv')} t
            LEFT JOIN identity i USING (TransactionID)
        ),
        dated AS (
            SELECT *,
                   (day - 1) // 7 + 1                         AS week,
                   -- 30-day blocks; the last block of the labelled file also takes days 181-182
                   {'least((day - 1) // 30 + 1, 6)' if labelled else '(day - 1) // 30 + 1'} AS month,
                   day - CAST(D1 AS INT)                      AS account_start_day
            FROM joined
        )
        SELECT *,
               -- LIKELY customer, not a confirmed one: same card, same billing area, same start day.
               CASE
                   WHEN D1 IS NULL    THEN 'unlinked'
                   WHEN addr1 IS NULL THEN 'no_address'
                   ELSE 'card_address_start'
               END AS id_method,
               CASE
                   WHEN D1 IS NULL    THEN 'T' || TransactionID
                   WHEN addr1 IS NULL THEN 'E' || card1 || '_' || coalesce(P_emaildomain, 'none') || '_' || account_start_day
                   ELSE 'A' || card1 || '_' || CAST(addr1 AS INT) || '_' || account_start_day
               END AS customer_id,
               {split_case if labelled else "'kaggle_test'"} AS split
        FROM dated
        ORDER BY TransactionDT, TransactionID""")

    # Nothing may be lost or duplicated by the join.
    raw_rows, raw_amount = con.execute(
        f"SELECT count(*), sum(TransactionAmt) FROM {csv(prefix + '_transaction.csv')}").fetchone()
    raw_ids = con.execute(f"SELECT count(*) FROM {csv(prefix + '_identity.csv')}").fetchone()[0]
    rows, amount, ids, no_split = con.execute(f"""
        SELECT count(*), sum(TransactionAmt), count(*) FILTER (has_identity), count(*) FILTER (split IS NULL)
        FROM {table}""").fetchone()
    assert (rows, ids, no_split) == (raw_rows, raw_ids, 0) and abs(amount - raw_amount) < 1, table

    con.execute(f"COPY {table} TO '{(PROCESSED / (table + '.parquet')).as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
    print(f"{table:<14}{rows:>9,} rows, {ids:,} with identity, USD {amount:,.0f}: matches the raw files")


build("transactions", "train", labelled=True)
build("kaggle_test", "test", labelled=False)
