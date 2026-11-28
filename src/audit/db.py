"""DuckDB helpers: expose raw CSVs as views and run .sql files."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from audit import config


def connect(raw_dir: Path = config.RAW_DIR) -> duckdb.DuckDBPyConnection:
    """Open an in-memory DuckDB with one view per raw eICU table."""
    con = duckdb.connect()
    for view, filename in config.TABLES.items():
        path = (raw_dir / filename).as_posix()
        con.execute(f"CREATE VIEW {view} AS SELECT * FROM read_csv('{path}')")
    con.execute(f"SET VARIABLE window_minutes = {int(config.WINDOW_MINUTES)}")
    return con


def run_sql_file(con: duckdb.DuckDBPyConnection, name: str) -> pd.DataFrame:
    """Run sql/<name> and return the final statement's result as a DataFrame."""
    sql = (config.SQL_DIR / name).read_text(encoding="utf-8")
    return con.sql(sql).df()
