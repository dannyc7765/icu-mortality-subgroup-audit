"""Hospital-grouped folds and out-of-fold predictions on synthetic data."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from audit.models import APACHE_FOR_LABEL, CATEGORICAL, LABELS, NUMERIC, hospital_folds, predict_all


@pytest.fixture(scope="module")
def synthetic() -> pd.DataFrame:
    """300 synthetic stays across 30 hospital IDs with the analysis-table columns."""
    rng = np.random.default_rng(0)
    n = 300
    df = pd.DataFrame(rng.normal(size=(n, len(NUMERIC))), columns=NUMERIC)
    df.iloc[rng.random((n, len(NUMERIC))) < 0.1] = np.nan  # some missing values
    df["sex"] = rng.choice(["Male", "Female"], n)
    df["admit_source"] = rng.choice(
        ["Emergency Department", "Floor", "Rare"], n, p=[0.6, 0.38, 0.02]
    )
    risk = 1 / (1 + np.exp(-(df["age_years"].fillna(0) - 1.5)))
    df["label_hosp_mort"] = (rng.random(n) < risk).astype(int)
    df["label_icu_mort"] = df["label_hosp_mort"] * (rng.random(n) < 0.6)
    for col in APACHE_FOR_LABEL.values():
        df[col] = rng.random(n)
    df["patientunitstayid"] = np.arange(n)
    df["hospitalid"] = rng.integers(0, 30, n)
    return df


def test_each_hospital_in_exactly_one_fold(synthetic: pd.DataFrame) -> None:
    """No hospital ID is split across folds, and every fold is used."""
    fold = hospital_folds(synthetic["hospitalid"])
    per_hospital = pd.Series(fold).groupby(synthetic["hospitalid"].to_numpy()).nunique()
    assert (per_hospital == 1).all()
    assert set(fold) == {0, 1, 2, 3, 4}


def test_every_stay_gets_one_valid_prediction(synthetic: pd.DataFrame) -> None:
    """Out-of-fold predictions exist for every stay, label and model, and are probabilities."""
    preds = predict_all(synthetic)
    pred_cols = [c for c in preds if c.startswith("pred_")]
    assert len(pred_cols) == 2 * len(LABELS)
    values = preds[pred_cols].to_numpy()
    assert np.isfinite(values).all()
    assert ((values > 0) & (values < 1)).all()


def test_predictions_are_deterministic(synthetic: pd.DataFrame) -> None:
    """Fixed seeds: two runs give identical predictions."""
    pd.testing.assert_frame_equal(predict_all(synthetic), predict_all(synthetic))


def test_unseen_category_does_not_crash(synthetic: pd.DataFrame) -> None:
    """A category never seen in training (or pooled as rare) is handled, not an error."""
    df = synthetic.copy()
    df.loc[df.index[:3], "admit_source"] = "Never seen"
    preds = predict_all(df)
    assert preds.filter(like="pred_").notna().all().all()
    assert set(CATEGORICAL) <= set(df.columns)
