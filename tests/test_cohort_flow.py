"""Cohort counts must match the documented exclusion flow."""

from __future__ import annotations

import duckdb
import pandas as pd

from audit import config
from audit.extract import flow_markdown


def flow(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Return the cohort_flow table ordered by step."""
    return con.sql("SELECT * FROM cohort_flow ORDER BY step").df()


def test_flow_is_consistent(extracted: duckdb.DuckDBPyConnection) -> None:
    """Counts never increase, removals add up, and the last step equals the cohort size."""
    f = flow(extracted)
    assert f["stays"].is_monotonic_decreasing
    drops = (f["stays"].shift() - f["stays"]).iloc[1:]
    assert drops.tolist() == f["stays_removed"].iloc[1:].tolist()
    assert f["stays"].iloc[0] - f["stays_removed"].sum() == f["stays"].iloc[-1]
    cohort_n = extracted.sql("SELECT count(*) FROM cohort").fetchall()[0][0]
    assert f["stays"].iloc[-1] == cohort_n


def test_fixture_flow_exact(fixture_con: duckdb.DuckDBPyConnection) -> None:
    """Each planted fixture stay is removed at the step designed to remove it."""
    f = flow(fixture_con)
    # 13 stays -> 102, 602 later stays | 301 blank age | 201 age 16 | 501, 601 < 24h
    #          -> 901 missing status | 1101 ICU death but hospital 'Alive'
    assert f["stays"].tolist() == [13, 11, 10, 9, 7, 6, 5]
    ids = fixture_con.sql("SELECT patientunitstayid FROM cohort ORDER BY 1").df()
    assert ids["patientunitstayid"].tolist() == [101, 401, 701, 801, 1001]


def test_first_stay_rule_does_not_fall_back(fixture_con: duckdb.DuckDBPyConnection) -> None:
    """P06's first stay is < 24h, so the patient is excluded rather than using stay 602."""
    n = fixture_con.sql("SELECT count(*) FROM cohort WHERE uniquepid = 'P06'").fetchall()[0][0]
    assert n == 0


def test_real_flow_report_matches_table(real_con: duckdb.DuckDBPyConnection) -> None:
    """reports/cohort_flow.md is exactly what the current cohort_flow table renders to."""
    on_disk = (config.REPORTS_DIR / "cohort_flow.md").read_text(encoding="utf-8")
    assert on_disk == flow_markdown(flow(real_con)) + "\n"
