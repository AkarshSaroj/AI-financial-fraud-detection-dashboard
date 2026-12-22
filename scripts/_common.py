"""Shared paths, config and database connection."""

from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
DB_PATH = ROOT / "data" / "fraud.duckdb"
OUTPUTS = ROOT / "outputs"
FIGURES = OUTPUTS / "figures"


def load_config():
    return yaml.safe_load((ROOT / "config" / "assumptions.yaml").read_text())


def connect(read_only=True):
    cfg = load_config()["duckdb"]
    con = duckdb.connect(DB_PATH.as_posix(), read_only=read_only)
    con.execute(f"SET memory_limit='{cfg['memory_limit']}'")
    con.execute(f"SET threads={cfg['threads']}")
    con.execute("SET enable_progress_bar=false")
    return con
