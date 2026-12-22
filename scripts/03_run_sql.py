"""Run the fraud analysis queries in sql/ in order and save each result to outputs/sql_results/.

    .venv/bin/python scripts/03_run_sql.py
"""

from _common import OUTPUTS, ROOT, connect, load_config

OUT = OUTPUTS / "sql_results"
OUT.mkdir(parents=True, exist_ok=True)

cfg = load_config()
con = connect()
con.execute(f"SET VARIABLE last_day = {cfg['time_split']['validation'][1]}")
con.execute(f"SET VARIABLE train_last_day = {cfg['time_split']['train'][1]}")
con.execute(f"SET VARIABLE min_segment = {cfg['analysis']['min_segment_size']}")

for file in sorted((ROOT / "sql").glob("*.sql")):
    con.execute(file.read_text())
    if file.name.startswith("00"):
        continue
    df = con.df()
    df.to_csv(OUT / f"{file.stem}.csv", index=False)
    print(f"\n== {file.name}\n{df.to_string(index=False)}")

# Check the working table against the full database: same rows, fraud count and amount, and no final test days.
check = """SELECT count(*), sum({fraud}), round(sum(amount_inr)) FROM {table} WHERE split IN ('train', 'validation')"""
ours = con.execute(check.format(fraud="is_fraud", table="base")).fetchone()
full = con.execute(check.format(fraud="isFraud", table="transactions")).fetchone()
assert ours == full, (ours, full)
print(f"\nTotals match the database: {ours[0]:,} transactions, {int(ours[1]):,} fraud, Rs {ours[2] / 1e7:,.1f} crore")
