"""DuckDB helpers: expose raw CSVs as views and run .sql files."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from audit import config


def raw_file(raw_dir: Path, filename: str) -> Path:
    """Return the raw file path, falling back from .csv.gz to plain .csv (test fixtures)."""
    path = raw_dir / filename
    if not path.exists() and filename.endswith(".gz"):
        path = raw_dir / filename.removesuffix(".gz")
    return path


def connect(
    raw_dir: Path = config.RAW_DIR, database: Path | str = ":memory:"
) -> duckdb.DuckDBPyConnection:
    """Open DuckDB with one view per raw eICU table and window_minutes set."""
    con = duckdb.connect(str(database))
    for view, filename in config.TABLES.items():
        path = raw_file(raw_dir, filename).as_posix()
        con.execute(f"CREATE OR REPLACE VIEW {view} AS SELECT * FROM read_csv('{path}')")
    con.execute(f"SET VARIABLE window_minutes = {int(config.WINDOW_MINUTES)}")
    return con


def run_sql_file(con: duckdb.DuckDBPyConnection, name: str) -> pd.DataFrame:
    """Run sql/<name> (one SELECT) and return its result as a DataFrame."""
    sql = (config.SQL_DIR / name).read_text(encoding="utf-8")
    return con.sql(sql).df()


def execute_sql_file(con: duckdb.DuckDBPyConnection, name: str) -> None:
    """Execute sql/<name>, which may contain several CREATE statements."""
    con.execute((config.SQL_DIR / name).read_text(encoding="utf-8"))
