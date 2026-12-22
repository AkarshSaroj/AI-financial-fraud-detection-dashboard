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
4. Check the data: `.venv/bin/python scripts/check_data.py`

**Author:** [Akarsh Saroj](https://www.linkedin.com/in/akarshsaroj)
