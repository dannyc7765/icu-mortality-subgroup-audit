"""Metrics, bootstrap CIs and subgroup tables on pooled out-of-fold predictions."""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from audit import config
from audit.extract import analysis_table
from audit.models import APACHE_FOR_LABEL, LABELS, MODELS, PREDICTIONS_CSV

N_BOOT = 1000
MIN_EVENTS = 20
TOO_SMALL = "too small to interpret"
METRICS = ["auroc", "auprc", "brier"]
GROUPINGS = ["sex", "age_band", "ethnicity", "region", "bed_size", "hospitalid"]
AGE_BINS = [18, 45, 65, 80, 91]  # right-open: 18-44, 45-64, 65-79, 80-90
AGE_LABELS = ["18-44", "45-64", "65-79", "80+"]
TABLES_DIR = config.REPORTS_DIR / "tables"


def point_metrics(y: np.ndarray, p: np.ndarray) -> dict[str, float]:
    """AUROC, AUPRC and Brier score; ranking metrics are NaN if only one class is present."""
    both = 0 < y.sum() < len(y)
    return {
        "auroc": roc_auc_score(y, p) if both else np.nan,
        "auprc": average_precision_score(y, p) if both else np.nan,
        "brier": brier_score_loss(y, p),
    }


def bootstrap_ci(
    y: np.ndarray, p: np.ndarray, n_boot: int = N_BOOT, seed: int = config.SEED
) -> dict[str, tuple[float, float]]:
    """Percentile 95% CIs from resampling stays with replacement (one-class resamples skipped)."""
    rng = np.random.default_rng(seed)
    draws: dict[str, list[float]] = {m: [] for m in METRICS}
    for _ in range(n_boot):
        idx = rng.integers(0, len(y), len(y))
        if 0 < y[idx].sum() < len(idx):
            for m, v in point_metrics(y[idx], p[idx]).items():
                draws[m].append(v)
    return {m: tuple(np.percentile(v, [2.5, 97.5])) for m, v in draws.items()}


def summarize(y: np.ndarray, p: np.ndarray) -> dict[str, object]:
    """n, events, metrics, and CIs; CIs only when the group has >= MIN_EVENTS events."""
    y, p = np.asarray(y, dtype=int), np.asarray(p, dtype=float)
    events = int(y.sum())
    row: dict[str, object] = {"n": len(y), "events": events, **point_metrics(y, p)}
    enough = events >= MIN_EVENTS
    cis = bootstrap_ci(y, p) if enough else {}
    for m in METRICS:
        row[f"{m}_lo"], row[f"{m}_hi"] = cis.get(m, (np.nan, np.nan))
    row["note"] = "" if enough else TOO_SMALL
    return row


def add_age_band(df: pd.DataFrame) -> pd.DataFrame:
    """Add an age_band column from age_years."""
    band = pd.cut(df["age_years"], AGE_BINS, right=False, labels=AGE_LABELS)
    return df.assign(age_band=band.astype(str))


def predictor_columns(label: str) -> dict[str, str]:
    """Map predictor name -> prediction column for one label."""
    return {name: f"pred_{label}_{name}" for name in MODELS}


def overall_table(df: pd.DataFrame) -> pd.DataFrame:
    """Overall metrics for each label x model on all stays."""
    rows = []
    for label in LABELS:
        for name, col in predictor_columns(label).items():
            rows.append({"label": label, "predictor": name, **summarize(df[label], df[col])})
    return pd.DataFrame(rows)


def apache_table(df: pd.DataFrame) -> pd.DataFrame:
    """APACHE IVa vs both models, restricted to stays that have an APACHE prediction."""
    rows = []
    for label, apache_col in APACHE_FOR_LABEL.items():
        sub = df[df[apache_col].notna()]
        cols = {"apache_iva": apache_col, **predictor_columns(label)}
        for name, col in cols.items():
            rows.append({"label": label, "predictor": name, **summarize(sub[label], sub[col])})
    return pd.DataFrame(rows)


def paired_auroc_difference(
    y: np.ndarray,
    p_model: np.ndarray,
    p_ref: np.ndarray,
    n_boot: int = N_BOOT,
    seed: int = config.SEED,
) -> tuple[float, float, float]:
    """AUROC(model) - AUROC(ref) and a paired percentile 95% CI (same resample for both)."""
    y, p_model, p_ref = (np.asarray(a) for a in (y, p_model, p_ref))
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(y), len(y))
        if 0 < y[idx].sum() < len(idx):
            diffs.append(roc_auc_score(y[idx], p_model[idx]) - roc_auc_score(y[idx], p_ref[idx]))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return roc_auc_score(y, p_model) - roc_auc_score(y, p_ref), float(lo), float(hi)


def apache_paired_table(df: pd.DataFrame) -> pd.DataFrame:
    """Each model vs APACHE IVa on the stays with an APACHE score: paired AUROC difference."""
    rows = []
    for label, apache_col in APACHE_FOR_LABEL.items():
        sub = df[df[apache_col].notna()]
        y, p_ref = sub[label].to_numpy(), sub[apache_col].to_numpy()
        for name, col in predictor_columns(label).items():
            diff, lo, hi = paired_auroc_difference(y, sub[col].to_numpy(), p_ref)
            rows.append(
                {
                    "label": label,
                    "predictor": name,
                    "n": len(sub),
                    "events": int(y.sum()),
                    "auroc_model": roc_auc_score(y, sub[col]),
                    "auroc_apache": roc_auc_score(y, p_ref),
                    "diff": diff,
                    "diff_lo": lo,
                    "diff_hi": hi,
                }
            )
    return pd.DataFrame(rows)


def subgroup_table(df: pd.DataFrame) -> pd.DataFrame:
    """Metrics for every grouping x group x label x model."""
    rows = []
    for grouping in GROUPINGS:
        for group, sub in df.groupby(grouping, sort=True):
            for label in LABELS:
                for name, col in predictor_columns(label).items():
                    rows.append(
                        {
                            "grouping": grouping,
                            "group": str(group),
                            "label": label,
                            "predictor": name,
                            **summarize(sub[label], sub[col]),
                        }
                    )
    return pd.DataFrame(rows)


def load_evaluation_frame() -> pd.DataFrame:
    """Join cohort attributes to the saved out-of-fold predictions."""
    con = duckdb.connect(str(config.PROCESSED_DB), read_only=True)
    cohort = analysis_table(con)[
        ["patientunitstayid", "sex", "age_years", "ethnicity", "region", "bed_size"]
    ]
    con.close()
    preds = pd.read_csv(PREDICTIONS_CSV)
    return add_age_band(preds.merge(cohort, on="patientunitstayid", validate="one_to_one"))


def run() -> dict[str, pd.DataFrame]:
    """Compute all evaluation tables and save them as CSVs in reports/tables/."""
    df = load_evaluation_frame()
    tables = {
        "overall": overall_table(df),
        "apache": apache_table(df),
        "apache_paired": apache_paired_table(df),
        "subgroups": subgroup_table(df),
    }
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(TABLES_DIR / f"{name}.csv", index=False, float_format="%.4f")
    return tables


if __name__ == "__main__":
    for name, table in run().items():
        print(f"\n{name}: {len(table)} rows")
        print(table.head(8).to_string(index=False))
