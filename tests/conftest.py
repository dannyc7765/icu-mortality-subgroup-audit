"""Shared pytest fixtures: raw real data, and extracted tables from fixture or real data."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from audit import config
from audit.db import connect
from audit.extract import build

FIXTURE_RAW = Path(__file__).parent / "fixtures" / "raw"


def raw_data_present() -> bool:
    """True if every raw eICU file this project uses has been downloaded."""
    return all((config.RAW_DIR / f).exists() for f in config.TABLES.values())


@pytest.fixture(scope="session")
def raw_con() -> duckdb.DuckDBPyConnection:
    """DuckDB connection over the real raw data; skips if it isn't downloaded (e.g. in CI)."""
    if not raw_data_present():
        pytest.skip("raw eICU demo data not downloaded (run scripts/download_data.py)")
    return connect()


@pytest.fixture(scope="session")
def fixture_con() -> duckdb.DuckDBPyConnection:
    """Extracted tables built from the tiny synthetic fixture CSVs (always available)."""
    con = connect(FIXTURE_RAW)
    build(con)
    return con


@pytest.fixture(scope="session")
def real_con() -> duckdb.DuckDBPyConnection:
    """The processed database built by run_all.py; skips if it doesn't exist."""
    if not config.PROCESSED_DB.exists():
        pytest.skip("processed database not built (run python run_all.py)")
    return duckdb.connect(str(config.PROCESSED_DB), read_only=True)


@pytest.fixture(params=["fixture", "real"])
def extracted(request: pytest.FixtureRequest) -> duckdb.DuckDBPyConnection:
    """Run a test once on fixture-built tables and once on the real processed database."""
    return request.getfixturevalue(f"{request.param}_con")
