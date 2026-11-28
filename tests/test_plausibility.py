"""Plausibility tests: physiological ranges, label consistency and prevalence."""

from __future__ import annotations

import duckdb
import pytest

from audit import config


@pytest.mark.parametrize("feature", config.FEATURES)
def test_values_in_plausible_range(extracted: duckdb.DuckDBPyConnection, feature: str) -> None:
    """Every extracted measurement lies inside its plausible range."""
    lo, hi = config.PLAUSIBLE_RANGES[feature]
    bad = extracted.sql(
        f"""SELECT count(*) FROM feature_values
            WHERE feature = '{feature}' AND (value < {lo} OR value > {hi})"""
    ).fetchall()[0][0]
    assert bad == 0, f"{bad} implausible {feature} values"


def test_fixture_artifact_removed_and_logged(fixture_con: duckdb.DuckDBPyConnection) -> None:
    """Planted heart rate 0 for stay 401 is dropped, counted in cleaning_log, not in features."""
    log = fixture_con.sql("SELECT * FROM cleaning_log").df().set_index("feature")
    assert log.loc["heart_rate", "values_removed"] == 1
    hr_min = fixture_con.sql(
        "SELECT heart_rate_min FROM features WHERE patientunitstayid = 401"
    ).fetchall()[0][0]
    assert hr_min == 90


def test_fixture_contradictory_labels_excluded(fixture_con: duckdb.DuckDBPyConnection) -> None:
    """Planted stay 1101 (ICU 'Expired', hospital 'Alive') is not in the cohort."""
    n = fixture_con.sql("SELECT count(*) FROM cohort WHERE patientunitstayid = 1101")
    assert n.fetchall()[0][0] == 0


def test_age_in_range(extracted: duckdb.DuckDBPyConnection) -> None:
    """Cohort ages lie within AGE_RANGE (adults, 90 = '> 89')."""
    lo, hi = config.AGE_RANGE
    bad = extracted.sql(
        f"SELECT count(*) FROM cohort WHERE age_years < {lo} OR age_years > {hi}"
    ).fetchall()[0][0]
    assert bad == 0


def test_icu_death_implies_hospital_death(extracted: duckdb.DuckDBPyConnection) -> None:
    """A patient who died in the ICU must also have died in hospital (Label B implies A)."""
    bad = extracted.sql(
        "SELECT count(*) FROM cohort WHERE label_icu_mort = 1 AND label_hosp_mort = 0"
    ).fetchall()[0][0]
    assert bad == 0, f"{bad} stays: ICU death but hospital discharge 'Alive'"


@pytest.mark.parametrize("label", list(config.PREVALENCE_BOUNDS))
def test_real_label_prevalence_is_sane(real_con: duckdb.DuckDBPyConnection, label: str) -> None:
    """Mortality prevalence on the real cohort falls within broad ICU-literature bounds."""
    lo, hi = config.PREVALENCE_BOUNDS[label]
    prevalence = real_con.sql(f"SELECT avg({label}) FROM cohort").fetchall()[0][0]
    assert lo <= prevalence <= hi, f"{label} prevalence {prevalence:.3f}"


def test_fixture_labels(fixture_con: duckdb.DuckDBPyConnection) -> None:
    """Fixture labels: 701 died in ICU; 801 died in hospital after leaving the ICU."""
    df = fixture_con.sql("SELECT * FROM cohort").df().set_index("patientunitstayid")
    assert df["label_hosp_mort"].sum() == 2
    assert df["label_icu_mort"].sum() == 1
    assert df.loc[801, "label_hosp_mort"] == 1 and df.loc[801, "label_icu_mort"] == 0
