"""Models and hospital-grouped out-of-fold predictions."""

from __future__ import annotations

from collections.abc import Callable

import duckdb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from audit import config
from audit.extract import analysis_table

N_FOLDS = 5
NUMERIC = [
    "age_years",
    *[f"{f}_{s}" for f in config.FEATURES for s in config.STATS],
    "lactate_measured",
]
CATEGORICAL = ["sex", "admit_source"]
LABELS = {"label_hosp_mort": "A: in-hospital mortality", "label_icu_mort": "B: ICU mortality"}
APACHE_FOR_LABEL = {
    "label_hosp_mort": "apache_pred_hosp_mort",
    "label_icu_mort": "apache_pred_icu_mort",
}
PREDICTIONS_CSV = config.PROCESSED_DIR / "oof_predictions.csv"


def one_hot() -> OneHotEncoder:
    """One-hot encoder that pools categories with < 20 stays into 'infrequent'."""
    return OneHotEncoder(
        handle_unknown="infrequent_if_exist", min_frequency=20, sparse_output=False
    )


def make_logistic() -> Pipeline:
    """Median imputation + missingness indicators + standardization -> logistic regression."""
    numeric = make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler())
    prep = ColumnTransformer([("num", numeric, NUMERIC), ("cat", one_hot(), CATEGORICAL)])
    return make_pipeline(prep, LogisticRegression(max_iter=5000))


def make_hgb() -> Pipeline:
    """Histogram gradient boosting; it handles missing values natively, so no imputation."""
    prep = ColumnTransformer([("num", "passthrough", NUMERIC), ("cat", one_hot(), CATEGORICAL)])
    return make_pipeline(prep, HistGradientBoostingClassifier(random_state=config.SEED))


MODELS: dict[str, Callable[[], Pipeline]] = {"logistic": make_logistic, "hgb": make_hgb}


def hospital_folds(groups: pd.Series) -> np.ndarray:
    """Assign each row a fold 0-4 so that every hospital ID lands in exactly one fold."""
    fold = np.full(len(groups), -1)
    splitter = GroupKFold(n_splits=N_FOLDS)
    for k, (_, test_idx) in enumerate(splitter.split(groups, groups=groups)):
        fold[test_idx] = k
    return fold


def oof_predict(df: pd.DataFrame, label: str, make_model: Callable[[], Pipeline]) -> np.ndarray:
    """Predict each row with a model trained only on the other folds' hospitals."""
    pred = np.full(len(df), np.nan)
    for k in range(N_FOLDS):
        test = df["fold"].to_numpy() == k
        model = make_model().fit(df.loc[~test, NUMERIC + CATEGORICAL], df.loc[~test, label])
        pred[test] = model.predict_proba(df.loc[test, NUMERIC + CATEGORICAL])[:, 1]
    return pred


def predict_all(df: pd.DataFrame) -> pd.DataFrame:
    """Return per-stay out-of-fold predictions for every model x label, plus APACHE."""
    df = df.assign(fold=hospital_folds(df["hospitalid"]))
    out = df[["patientunitstayid", "hospitalid", "fold", *LABELS, *APACHE_FOR_LABEL.values()]]
    out = out.copy()
    for label in LABELS:
        for name, make_model in MODELS.items():
            out[f"pred_{label}_{name}"] = oof_predict(df, label, make_model)
    return out


def run() -> pd.DataFrame:
    """Fit all models on the processed cohort and save out-of-fold predictions."""
    con = duckdb.connect(str(config.PROCESSED_DB), read_only=True)
    df = analysis_table(con)
    con.close()
    preds = predict_all(df)
    preds.to_csv(PREDICTIONS_CSV, index=False)
    return preds


if __name__ == "__main__":
    p = run()
    print(p.groupby("fold").agg(stays=("fold", "size"), hospital_ids=("hospitalid", "nunique")))
