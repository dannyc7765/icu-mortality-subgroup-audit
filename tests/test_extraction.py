"""Structure and leakage tests on the extracted tables."""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
import pytest

from audit import config
from audit.extract import analysis_table, cleaning_log, missingness_markdown


def scalar(con: duckdb.DuckDBPyConnection, sql: str) -> object:
    """Return the single value of a one-row, one-column query."""
    return con.sql(sql).fetchall()[0][0]


# --- one row per stay, no duplicate keys --------------------------------------------------


@pytest.mark.parametrize("table", ["cohort", "features", "apache"])
def test_one_row_per_stay(extracted: duckdb.DuckDBPyConnection, table: str) -> None:
    """Each table has exactly one row per stay and no NULL keys."""
    rows, distinct, nulls = con_counts(extracted, table)
    assert nulls == 0
    assert rows == distinct


def con_counts(con: duckdb.DuckDBPyConnection, table: str) -> tuple[int, int, int]:
    """Return (rows, distinct stay ids, NULL stay ids) for a table."""
    return con.sql(
        f"""SELECT count(*), count(DISTINCT patientunitstayid),
                   count(*) FILTER (WHERE patientunitstayid IS NULL) FROM {table}"""
    ).fetchall()[0]


def test_tables_cover_same_stays(extracted: duckdb.DuckDBPyConnection) -> None:
    """features and apache contain exactly the cohort's stays."""
    cohort = set(extracted.sql("SELECT patientunitstayid FROM cohort").df()["patientunitstayid"])
    for table in ["features", "apache"]:
        ids = extracted.sql(f"SELECT patientunitstayid FROM {table}").df()["patientunitstayid"]
        assert set(ids) == cohort, table


def test_one_stay_per_patient(extracted: duckdb.DuckDBPyConnection) -> None:
    """No patient (uniquepid) appears twice in the cohort."""
    assert scalar(extracted, "SELECT count(*) - count(DISTINCT uniquepid) FROM cohort") == 0


# --- leakage: nothing from outside the first 24h ------------------------------------------


def test_no_values_outside_window(extracted: duckdb.DuckDBPyConnection) -> None:
    """Every measurement feeding a feature lies in [0, WINDOW_MINUTES)."""
    outside = scalar(
        extracted,
        f"""SELECT count(*) FROM feature_values
            WHERE offset_min < 0 OR offset_min >= {config.WINDOW_MINUTES}""",
    )
    assert outside == 0


def test_features_only_come_from_window_values(extracted: duckdb.DuckDBPyConnection) -> None:
    """Recomputing min/max/mean from feature_values reproduces the features table exactly."""
    long = extracted.sql("SELECT * FROM feature_values").df()
    agg = long.groupby(["patientunitstayid", "feature"])["value"].agg(config.STATS).unstack()
    agg.columns = [f"{feat}_{stat}" for stat, feat in agg.columns]
    features = extracted.sql("SELECT * FROM features").df().set_index("patientunitstayid")
    for col in agg.columns:
        expected = agg[col].reindex(features.index)
        assert np.allclose(features[col], expected, equal_nan=True), col


def test_fixture_window_boundaries(fixture_con: duckdb.DuckDBPyConnection) -> None:
    """Planted values at -30, 1440 and 1500 min (HR 160/150/170) are excluded."""
    row = fixture_con.sql("SELECT * FROM features WHERE patientunitstayid = 101").df().iloc[0]
    assert row["heart_rate_max"] == 110  # in-window values: 80, 100, 110 (1439 min)
    assert row["heart_rate_min"] == 80
    assert row["creatinine_mean"] == 1.0  # the pre-ICU 9.9 at -60 min is excluded
    stay_401 = fixture_con.sql("SELECT * FROM features WHERE patientunitstayid = 401").df()
    assert pd.isna(stay_401["creatinine_mean"].iloc[0])  # only creatinine was at 1600 min


def test_real_heart_rate_matches_independent_pandas(raw_con, real_con) -> None:
    """Window max heart rate recomputed straight from the raw CSV with pandas matches SQL."""
    cohort = real_con.sql("SELECT patientunitstayid FROM cohort").df()["patientunitstayid"]
    vp = pd.read_csv(
        config.RAW_DIR / "vitalPeriodic.csv.gz",
        usecols=["patientunitstayid", "observationoffset", "heartrate"],
    )
    lo, hi = config.PLAUSIBLE_RANGES["heart_rate"]
    in_window = vp[
        vp["patientunitstayid"].isin(cohort)
        & (vp["observationoffset"] >= 0)
        & (vp["observationoffset"] < config.WINDOW_MINUTES)
        & vp["heartrate"].between(lo, hi)
    ]
    expected = in_window.groupby("patientunitstayid")["heartrate"].max()
    got = real_con.sql("SELECT patientunitstayid, heart_rate_max FROM features").df()
    got = got.set_index("patientunitstayid")["heart_rate_max"].reindex(expected.index)
    assert np.allclose(got, expected)


# --- age ----------------------------------------------------------------------------------


def test_age_over_89_recoded_to_90(extracted: duckdb.DuckDBPyConnection) -> None:
    """'> 89' becomes 90; every other age parses as an integer equal to its raw text."""
    df = extracted.sql("SELECT age_raw, age_years FROM cohort").df()
    over = df["age_raw"].str.strip() == "> 89"
    assert (df.loc[over, "age_years"] == 90).all()
    assert (df.loc[~over, "age_years"] == df.loc[~over, "age_raw"].astype(int)).all()
    assert df["age_years"].notna().all()


def test_fixture_has_over_89_stay(fixture_con: duckdb.DuckDBPyConnection) -> None:
    """The fixture's '> 89' stay is kept, so the recoding test really exercises it."""
    assert scalar(fixture_con, "SELECT age_years FROM cohort WHERE patientunitstayid = 401") == 90


# --- hospitals and APACHE -----------------------------------------------------------------


def test_real_cohort_hospital_count(real_con: duckdb.DuckDBPyConnection) -> None:
    """The cohort spans the documented number of distinct hospital IDs."""
    n = scalar(real_con, "SELECT count(DISTINCT hospitalid) FROM cohort")
    assert n == config.EXPECTED_COHORT_HOSPITALS


def test_fixture_apache_uses_iva_and_drops_minus_one(fixture_con) -> None:
    """APACHE IVa is used (not IV), and -1 ('not computed') becomes NULL."""
    df = fixture_con.sql("SELECT * FROM apache").df().set_index("patientunitstayid")
    assert df.loc[101, "apache_pred_hosp_mort"] == pytest.approx(0.12)
    assert pd.isna(df.loc[401, "apache_pred_hosp_mort"])
    assert pd.isna(df.loc[1001, "apache_pred_hosp_mort"])  # no APACHE row at all


# --- missingness is reported for every feature --------------------------------------------


def test_missingness_reported_per_feature(extracted: duckdb.DuckDBPyConnection) -> None:
    """The missingness report has a row for every feature with the correct count."""
    df = analysis_table(extracted)
    text = missingness_markdown(df, cleaning_log(extracted))
    for f in config.FEATURES:
        n_missing = int(df[f"{f}_mean"].isna().sum())
        assert f"| {f} | {n_missing} |" in text, f
