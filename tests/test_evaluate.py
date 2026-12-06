"""Metric, bootstrap, subgroup and report-formatting code on known toy inputs."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from audit import config
from audit.evaluate import (
    MIN_EVENTS,
    TOO_SMALL,
    add_age_band,
    bootstrap_ci,
    paired_auroc_difference,
    point_metrics,
    summarize,
)
from audit.report import (
    FINDINGS_END,
    FINDINGS_START,
    README_END,
    README_START,
    fmt,
    key_findings,
    label_comparison,
    read_table,
)


def test_point_metrics_known_values() -> None:
    """AUROC/Brier match hand-computed values on a 4-stay example."""
    y = np.array([0, 0, 1, 1])
    p = np.array([0.1, 0.4, 0.35, 0.8])
    m = point_metrics(y, p)
    assert m["auroc"] == pytest.approx(0.75)  # 3 of 4 (event, non-event) pairs ranked right
    assert m["brier"] == pytest.approx(np.mean((p - y) ** 2))


def test_point_metrics_single_class_is_nan() -> None:
    """Ranking metrics are undefined when a group has no deaths."""
    m = point_metrics(np.zeros(5, dtype=int), np.linspace(0.1, 0.5, 5))
    assert np.isnan(m["auroc"]) and np.isnan(m["auprc"])
    assert not np.isnan(m["brier"])


def toy(n: int, events: int, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Return labels with `events` positives and informative noisy predictions."""
    rng = np.random.default_rng(seed)
    y = np.zeros(n, dtype=int)
    y[:events] = 1
    p = np.clip(0.2 + 0.4 * y + rng.normal(0, 0.15, n), 0.01, 0.99)
    return y, p


def test_bootstrap_is_reproducible_and_brackets_estimate() -> None:
    """Same seed gives the same CI, and the CI contains the point estimate."""
    y, p = toy(300, 40)
    ci1, ci2 = bootstrap_ci(y, p, n_boot=200), bootstrap_ci(y, p, n_boot=200)
    assert ci1 == ci2
    lo, hi = ci1["auroc"]
    assert lo <= point_metrics(y, p)["auroc"] <= hi


def test_small_group_flagged_without_ci() -> None:
    """Fewer than MIN_EVENTS events -> flagged, no CI computed."""
    y, p = toy(100, MIN_EVENTS - 1)
    row = summarize(y, p)
    assert row["note"] == TOO_SMALL
    assert np.isnan(row["auroc_lo"])
    assert row["events"] == MIN_EVENTS - 1 and row["n"] == 100


def test_large_group_gets_ci() -> None:
    """MIN_EVENTS or more events -> no flag and a finite CI."""
    y, p = toy(200, MIN_EVENTS)
    row = summarize(y, p)
    assert row["note"] == ""
    assert np.isfinite(row["auroc_lo"]) and np.isfinite(row["auroc_hi"])


def test_age_band_boundaries() -> None:
    """Band edges: 44 -> 18-44, 45 -> 45-64, 80 and 90 ('> 89') -> 80+."""
    df = add_age_band(pd.DataFrame({"age_years": [18, 44, 45, 64, 65, 79, 80, 90]}))
    assert df["age_band"].tolist() == [
        "18-44",
        "18-44",
        "45-64",
        "45-64",
        "65-79",
        "65-79",
        "80+",
        "80+",
    ]


def test_fmt() -> None:
    """Metric formatting with and without a CI, and for undefined values."""
    assert fmt(0.6961, 0.6466, 0.7426) == "0.696 (0.647-0.743)"
    assert fmt(0.5) == "0.500"
    assert fmt(float("nan")) == "n/a"


def test_interpretable_count_survives_csv_round_trip(tmp_path) -> None:
    """Regression: an empty note read back from CSV must still count as interpretable."""
    big, small = toy(200, MIN_EVENTS), toy(100, 5)
    rows = []
    for label in ["label_hosp_mort", "label_icu_mort"]:
        for group, (y, p) in [("big", big), ("small", small)]:
            row = {"grouping": "sex", "group": group, "label": label, "predictor": "logistic"}
            rows.append({**row, **summarize(y, p)})
    subgroups = pd.DataFrame(rows)
    overall = subgroups[subgroups["group"] == "big"]
    subgroups.to_csv(tmp_path / "s.csv", index=False)
    overall.to_csv(tmp_path / "o.csv", index=False)
    table = label_comparison(read_table(tmp_path / "o.csv"), read_table(tmp_path / "s.csv"))
    assert table["A interpretable subgroups"].iloc[0] == "1 of 2"


def test_paired_difference_identical_predictors_is_zero() -> None:
    """A predictor compared with itself has difference 0 and a CI of exactly [0, 0]."""
    y, p = toy(200, 30)
    assert paired_auroc_difference(y, p, p, n_boot=100) == (0.0, 0.0, 0.0)


def test_paired_difference_detects_better_model() -> None:
    """A clearly better predictor has a positive difference whose paired CI excludes 0."""
    y, good = toy(300, 40)
    noise = np.random.default_rng(1).random(300)  # uninformative reference
    diff, lo, hi = paired_auroc_difference(y, good, noise, n_boot=200)
    assert diff > 0 and lo > 0
    assert lo <= diff <= hi


def test_readme_has_results_markers() -> None:
    """README has exactly one generated results block for report.py to fill."""
    text = (config.ROOT / "README.md").read_text(encoding="utf-8")
    assert text.count(README_START) == 1 and text.count(README_END) == 1


def test_readme_has_findings_markers() -> None:
    """README has exactly one generated Key findings block for report.py to fill."""
    text = (config.ROOT / "README.md").read_text(encoding="utf-8")
    assert text.count(FINDINGS_START) == 1 and text.count(FINDINGS_END) == 1
    assert text.index(FINDINGS_START) < text.index(README_START)


def findings_tables(old_ci: tuple[float, float]) -> tuple[pd.DataFrame, ...]:
    """Minimal overall / subgroup / paired tables; old_ci is the 80+ AUROC CI for both models."""
    ci = {"auroc_lo": 0.6, "auroc_hi": 0.8}
    overall = pd.DataFrame(
        [
            {"label": "label_hosp_mort", "predictor": p, "n": 100, "events": 10, "auroc": 0.7, **ci}
            for p in ["logistic", "hgb"]
        ]
    )
    lo, hi = old_ci
    subgroups = pd.DataFrame(
        [
            {
                "grouping": "age_band",
                "group": "80+",
                "label": "label_hosp_mort",
                "predictor": p,
                "n": 30,
                "events": 4,
                "auroc": (lo + hi) / 2,
                "auroc_lo": lo,
                "auroc_hi": hi,
            }
            for p in ["logistic", "hgb"]
        ]
    )
    paired = pd.DataFrame(
        [
            {
                "label": "label_hosp_mort",
                "predictor": "hgb",
                "n": 90,
                "events": 9,
                "auroc_model": 0.7,
                "auroc_apache": 0.8,
                "diff": -0.1,
                "diff_lo": -0.2,
                "diff_hi": 0.01,
            }
        ]
    )
    return overall, subgroups, paired


def test_key_findings_reads_numbers_from_tables() -> None:
    """The 80+ bullet reports the table's CIs and deaths, and says 'near chance' only when
    both CIs include 0.5."""
    text = key_findings(*findings_tables((0.45, 0.65)))
    assert "0.550 (0.450-0.650)" in text
    assert "near chance for the oldest patients, who account for 4 of 10" in text
    assert "0 of 1 model-vs-APACHE comparisons" in text
    assert text.count("\n- ") == 3
    assert "near chance for the oldest" not in key_findings(*findings_tables((0.55, 0.75)))
