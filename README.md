# AI Fraud Detection Dashboard

> Work in progress: this project is being rebuilt on real card transactions.
> The first version (simulated data, Isolation Forest) is in the git history.

**Data:** [IEEE-CIS Fraud Detection](https://www.kaggle.com/competitions/ieee-fraud-detection) from Kaggle,
real online card transactions provided by Vesta. The data is not stored in this repo.

## Setup

1. Create the environment with Python 3.12:
   `python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt`
2. On a Mac without Homebrew's libomp, run `sh scripts/fix_lightgbm_libomp.sh`.
3. Accept the competition rules on Kaggle, download the data and unzip the CSVs into `data/raw/`.
4. Run the scripts in order with `.venv/bin/python`:

| Script | What it does |
|---|---|
| `scripts/check_data.py` | Prints row counts, fraud rate and time range of the raw files |
| `scripts/01_build_database.py` | Builds the DuckDB database, the estimated customer ID and the time split |
| `scripts/02_data_quality.py` | Data quality checks ([findings](outputs/data_quality_summary.md)) |
| `scripts/03_run_sql.py` | Runs the fraud analysis queries in `sql/` ([insights](outputs/sql_insights.md)) |
| `scripts/04_sql_charts.py` | Draws the charts |

Business assumptions (all placeholders) are in `config/assumptions.yaml`.

**Author:** [Akarsh Saroj](https://www.linkedin.com/in/akarshsaroj)
