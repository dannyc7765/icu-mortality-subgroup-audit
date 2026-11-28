"""Checks on the raw downloaded data (skipped when the data isn't present)."""

from __future__ import annotations

import duckdb
import pandas as pd

from audit import config
from audit.db import run_sql_file


def hospital_checks(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Run sql/00b_hospital_counts.sql and return {check_name: value}."""
    df = run_sql_file(con, "00b_hospital_counts.sql")
    return dict(zip(df["check_name"], df["value"].astype(int), strict=True))


def test_raw_hospital_count_matches_documented(raw_con: duckdb.DuckDBPyConnection) -> None:
    """Distinct hospitalid count equals the documented value, by SQL and by pandas."""
    by_sql = hospital_checks(raw_con)["distinct hospitalid in patient"]
    by_pandas = pd.read_csv(config.RAW_DIR / "patient.csv.gz")["hospitalid"].nunique()
    assert by_sql == by_pandas, "SQL and pandas disagree on the hospital count"
    assert by_sql == config.EXPECTED_RAW_HOSPITALS


def test_every_stay_has_a_known_hospital(raw_con: duckdb.DuckDBPyConnection) -> None:
    """No NULL hospitalid, and every hospitalid exists in the hospital table."""
    checks = hospital_checks(raw_con)
    assert checks["stays with NULL hospitalid"] == 0
    assert checks["hospitalids in patient missing from hospital table"] == 0


def test_hospitalid_is_internally_consistent(raw_con: duckdb.DuckDBPyConnection) -> None:
    """A hospitalization or ward never spans two hospitalids (so it acts like a real ID)."""
    checks = hospital_checks(raw_con)
    assert checks["hospitalizations spanning >1 hospitalid"] == 0
    assert checks["wards spanning >1 hospitalid"] == 0
