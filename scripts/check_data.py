"""Print basic facts about the raw IEEE-CIS files: sizes, fraud rate, identity coverage, time range."""
from pathlib import Path

import duckdb

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
FILES = ["train_transaction", "train_identity", "test_transaction", "test_identity", "sample_submission"]

missing = [f for f in FILES if not (RAW / f"{f}.csv").exists()]
if missing:
    raise SystemExit(f"Missing in {RAW}: {', '.join(f + '.csv' for f in missing)}")

con = duckdb.connect()
for f in FILES:
    con.execute(f"CREATE TABLE {f} AS SELECT * FROM read_csv(?, sample_size=-1)", [str(RAW / f"{f}.csv")])
    rows = con.execute(f"SELECT count(*) FROM {f}").fetchone()[0]
    cols = len(con.execute(f"DESCRIBE {f}").fetchall())
    print(f"{f:<20}{rows:>10,} rows {cols:>4} columns")

n, ids, fraud = con.execute(
    "SELECT count(*), count(DISTINCT TransactionID), sum(isFraud) FROM train_transaction").fetchone()
print(f"\ntrain fraud: {fraud:,} of {n:,} ({fraud / n:.3%}); distinct TransactionID: {ids:,}")

for s in ("train", "test"):
    total, matched, lo, hi = con.execute(f"""
        SELECT count(*), count(i.TransactionID), min(TransactionDT), max(TransactionDT)
        FROM {s}_transaction t
        LEFT JOIN (SELECT DISTINCT TransactionID FROM {s}_identity) i USING (TransactionID)""").fetchone()
    print(f"{s}: identity for {matched:,} of {total:,} ({matched / total:.1%}); "
          f"TransactionDT {lo:,} to {hi:,} s (day {lo / 86400:.1f} to {hi / 86400:.1f})")
