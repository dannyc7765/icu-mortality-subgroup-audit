"""Shared pytest fixtures."""

from __future__ import annotations

import duckdb
import pytest

from audit import config
from audit.db import connect


def raw_data_present() -> bool:
    """True if every raw eICU file this project uses has been downloaded."""
    return all((config.RAW_DIR / f).exists() for f in config.TABLES.values())


@pytest.fixture(scope="session")
def raw_con() -> duckdb.DuckDBPyConnection:
    """DuckDB connection over the real raw data; skips if it isn't downloaded (e.g. in CI)."""
    if not raw_data_present():
        pytest.skip("raw eICU demo data not downloaded (run scripts/download_data.py)")
    return connect()
