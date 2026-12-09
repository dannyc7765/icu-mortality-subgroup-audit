"""Reshape existing results into tidy CSVs for the Power BI dashboard.

Reads only files the pipeline already wrote (reports/tables/*.csv and reports/cohort_flow.md);
computes no new metrics. Run from the repo root after `python run_all.py`:

    python dashboard/export_csvs.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from audit.evaluate import MIN_EVENTS, TOO_SMALL  # noqa: E402
from audit.models import LABELS  # noqa: E402
from audit.report import GROUPING_TITLES, PREDICTOR_NAMES  # noqa: E402

TABLES = ROOT / "reports" / "tables"
FLOW_MD = ROOT / "reports" / "cohort_flow.md"
OUT = Path(__file__).resolve().parent / "data"
GROUPING_NAMES = {**GROUPING_TITLES, "hospitalid": "Hospital ID"}


def named(df: pd.DataFrame) -> pd.DataFrame:
    """Swap code names (label_hosp_mort, hgb) for the display names REPORT.md uses.

    bar_label ("A: in-hospital mortality | Gradient boosting") gives each bar on the
    Overview page its own axis label, so those charts need no legend.
    """
    df = df.assign(
        label=df["label"].map(LABELS),
        model=df["predictor"].map(PREDICTOR_NAMES),
    )
    return df.assign(bar_label=df["label"] + " | " + df["model"])


def overall() -> pd.DataFrame:
    """Overall AUROC with 95% CI, one row per mortality definition x model."""
    df = named(pd.read_csv(TABLES / "overall.csv"))
    return df[["bar_label", "label", "model", "n", "events", "auroc", "auroc_lo", "auroc_hi"]]


def subgroups() -> pd.DataFrame:
    """Subgroup AUROC with 95% CI and a too-few-events flag."""
    df = named(pd.read_csv(TABLES / "subgroups.csv", dtype={"group": str}))
    df = df.assign(
        grouping=df["grouping"].map(GROUPING_NAMES),
        too_few_events=df["note"].eq(TOO_SMALL),
    )
    # The flag must agree with the rule the pipeline used; fail loudly if it ever drifts.
    if not df["too_few_events"].equals(df["events"] < MIN_EVENTS):
        raise ValueError("too_few_events disagrees with events < MIN_EVENTS")
    cols = ["grouping", "group", "label", "model", "n", "events"]
    return df[cols + ["auroc", "auroc_lo", "auroc_hi", "too_few_events"]]


def apache_auroc() -> pd.DataFrame:
    """AUROC with 95% CI for APACHE IVa and both models on the stays that have an APACHE score."""
    df = named(pd.read_csv(TABLES / "apache.csv"))
    return df[["bar_label", "label", "model", "n", "events", "auroc", "auroc_lo", "auroc_hi"]]


def apache_paired() -> pd.DataFrame:
    """Paired AUROC difference (model minus APACHE IVa) with its 95% CI."""
    df = named(pd.read_csv(TABLES / "apache_paired.csv"))
    df = df.rename(
        columns={
            "diff": "auroc_diff",
            "diff_lo": "auroc_diff_lo",
            "diff_hi": "auroc_diff_hi",
        }
    )
    cols = ["bar_label", "label", "model", "n", "events", "auroc_model", "auroc_apache"]
    return df[cols + ["auroc_diff", "auroc_diff_lo", "auroc_diff_hi"]]


def cohort_flow() -> pd.DataFrame:
    """Cohort exclusion steps, parsed from the markdown table extract.py writes."""
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in FLOW_MD.read_text("utf-8").splitlines()
        if line.startswith("|")
    ]
    header, body = rows[0], rows[2:]  # rows[1] is the --- separator
    df = pd.DataFrame(body, columns=header)
    for col in ["step", "stays", "stays_removed", "hospital_ids"]:
        df[col] = df[col].astype(int)
    return df


def main() -> None:
    OUT.mkdir(exist_ok=True)
    tables = {
        "overall_auroc.csv": overall(),
        "subgroup_auroc.csv": subgroups(),
        "apache_auroc.csv": apache_auroc(),
        "apache_paired_diff.csv": apache_paired(),
        "cohort_flow.csv": cohort_flow(),
    }
    for name, df in tables.items():
        df.to_csv(OUT / name, index=False)
        print(f"{name}: {len(df)} rows")


if __name__ == "__main__":
    main()
