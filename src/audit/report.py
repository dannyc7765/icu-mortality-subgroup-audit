"""Write reports/REPORT.md, reports/per_hospital.md and the README generated blocks."""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from audit import config
from audit.evaluate import GROUPINGS, MIN_EVENTS, N_BOOT, TOO_SMALL
from audit.markdown import df_to_markdown
from audit.models import LABELS, N_FOLDS

PREDICTOR_NAMES = {
    "logistic": "Logistic regression",
    "hgb": "Gradient boosting",
    "apache_iva": "APACHE IVa",
}
GROUPING_TITLES = {
    "sex": "Sex",
    "age_band": "Age band",
    "ethnicity": "Ethnicity (as recorded in eICU)",
    "region": "Hospital region",
    "bed_size": "Hospital bed-size category",
}
README_START, README_END = "<!-- results:start -->", "<!-- results:end -->"
FINDINGS_START, FINDINGS_END = "<!-- findings:start -->", "<!-- findings:end -->"
OLDEST_BAND = "80+"


def fmt(value: float, lo: float = np.nan, hi: float = np.nan) -> str:
    """Format a metric as '0.696 (0.647-0.743)', or 'n/a' when undefined."""
    if pd.isna(value):
        return "n/a"
    if pd.isna(lo):
        return f"{value:.3f}"
    return f"{value:.3f} ({lo:.3f}-{hi:.3f})"


def metric_view(table: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Turn a metrics table into display columns: keys, n, events, AUROC, AUPRC, Brier, note."""
    out = table[keys].copy()
    if "predictor" in out:
        out["predictor"] = out["predictor"].map(PREDICTOR_NAMES)
    if "label" in out:
        out["label"] = out["label"].map(LABELS)
    out["n"], out["events"] = table["n"], table["events"]
    for m, name in [("auroc", "AUROC"), ("auprc", "AUPRC"), ("brier", "Brier")]:
        out[f"{name} (95% CI)"] = [
            fmt(v, lo, hi)
            for v, lo, hi in zip(table[m], table[f"{m}_lo"], table[f"{m}_hi"], strict=True)
        ]
    out["note"] = table["note"].fillna("")
    return out


def label_comparison(overall: pd.DataFrame, subgroups: pd.DataFrame) -> pd.DataFrame:
    """Side-by-side Label A vs Label B: events, AUROC, and interpretable subgroup counts."""
    non_hosp = subgroups[subgroups["grouping"] != "hospitalid"]
    rows = []
    for predictor in overall["predictor"].unique():
        row = {"predictor": PREDICTOR_NAMES[predictor]}
        for label, title in LABELS.items():
            o = overall[(overall["label"] == label) & (overall["predictor"] == predictor)].iloc[0]
            s = non_hosp[(non_hosp["label"] == label) & (non_hosp["predictor"] == predictor)]
            short = title.split(":")[0]
            row[f"{short} events"] = int(o["events"])
            row[f"{short} AUROC (95% CI)"] = fmt(o["auroc"], o["auroc_lo"], o["auroc_hi"])
            row[f"{short} interpretable subgroups"] = f"{(s['note'] == '').sum()} of {len(s)}"
        rows.append(row)
    return pd.DataFrame(rows)


def hospital_summary(subgroups: pd.DataFrame) -> pd.DataFrame:
    """Per label: hospital IDs, how many reach MIN_EVENTS, and the events-per-ID range."""
    hosp = subgroups[
        (subgroups["grouping"] == "hospitalid") & (subgroups["predictor"] == "logistic")
    ]
    rows = []
    for label, title in LABELS.items():
        h = hosp[hosp["label"] == label]
        rows.append(
            {
                "label": title,
                "hospital IDs": len(h),
                f"IDs with >= {MIN_EVENTS} events": int((h["events"] >= MIN_EVENTS).sum()),
                "IDs with 0 events": int((h["events"] == 0).sum()),
                "max events in one ID": int(h["events"].max()),
                "median stays per ID": float(h["n"].median()),
            }
        )
    return pd.DataFrame(rows)


def paired_view(paired: pd.DataFrame) -> pd.DataFrame:
    """Display table: model vs APACHE IVa AUROC on the same stays, with the paired difference."""
    return pd.DataFrame(
        {
            "label": paired["label"].map(LABELS),
            "model": paired["predictor"].map(PREDICTOR_NAMES),
            "n": paired["n"],
            "events": paired["events"],
            "model AUROC": paired["auroc_model"].map("{:.3f}".format),
            "APACHE IVa AUROC": paired["auroc_apache"].map("{:.3f}".format),
            "difference, model - APACHE (paired 95% CI)": [
                f"{d:+.3f} ({lo:+.3f} to {hi:+.3f})"
                for d, lo, hi in zip(
                    paired["diff"], paired["diff_lo"], paired["diff_hi"], strict=True
                )
            ],
            "CI excludes 0": np.where(
                (paired["diff_hi"] < 0) | (paired["diff_lo"] > 0), "yes", "no"
            ),
        }
    )


def paired_sentences(overall: pd.DataFrame, paired: pd.DataFrame) -> list[str]:
    """Plain statements computed from the paired bootstrap and the overall CI widths."""
    widths = overall["auroc_hi"] - overall["auroc_lo"]
    lines = [
        f"Overall AUROC 95% intervals are {widths.min():.2f} to {widths.max():.2f} wide "
        "(on a 0-1 scale)."
    ]
    for row in paired.itertuples(index=False):
        short, name = LABELS[row.label].split(": ")
        excludes = row.diff_hi < 0 or row.diff_lo > 0
        verdict = "excludes 0" if excludes else "includes 0"
        lines.append(
            f"Label {short} ({name}), {PREDICTOR_NAMES[row.predictor].lower()} minus APACHE "
            f"IVa on the same {row.n} stays: AUROC difference {row.diff:+.3f} "
            f"(paired 95% CI {row.diff_lo:+.3f} to {row.diff_hi:+.3f}); the interval {verdict}."
        )
    return lines


def report_markdown(
    flow: pd.DataFrame,
    overall: pd.DataFrame,
    apache: pd.DataFrame,
    paired: pd.DataFrame,
    subgroups: pd.DataFrame,
) -> str:
    """Assemble REPORT.md from the saved tables."""
    n = int(overall["n"].iloc[0])
    prevalence = overall[overall["predictor"] == "logistic"][["label", "n", "events"]].copy()
    prevalence["label"] = prevalence["label"].map(LABELS)
    prevalence["prevalence %"] = (100 * prevalence["events"] / prevalence["n"]).round(1)
    parts = [
        "# ICU mortality subgroup audit: results",
        "Generated by `python run_all.py` (`src/audit/report.py`). Every number below is read "
        "from pipeline outputs in `reports/tables/`. Data: eICU-CRD Demo v2.0.1. "
        "**This is a demo-sized subset; the models are not clinically valid.**",
        "## How to read this",
        f"- Models are evaluated with {N_FOLDS}-fold cross-validation grouped by hospital ID: "
        "every stay is predicted by a model that never saw any stay from its hospital ID. "
        "Metrics use the pooled out-of-fold predictions, so they describe the modelling "
        "procedure, not one single fitted model.",
        f"- 95% CIs come from {N_BOOT} bootstrap resamples of stays (percentile method).",
        f"- Groups with fewer than {MIN_EVENTS} deaths are marked '{TOO_SMALL}': their point "
        "estimates are shown but no CI is computed, and they should not be compared.",
        f"- With {n} stays most intervals are wide. Model-vs-APACHE comparisons use a paired "
        f"bootstrap ({N_BOOT} resamples) of the AUROC difference on the same stays; no other "
        "comparison in this report is formally tested.",
        "## Cohort",
        df_to_markdown(flow),
        df_to_markdown(prevalence),
        "## Overall performance",
        df_to_markdown(metric_view(overall, ["label", "predictor"])),
        "## Baseline: APACHE IVa predicted mortality",
        "APACHE IVa is computed by eICU from first-day data including diagnosis and "
        "Glasgow Coma Scale, which this project's minimal feature set does not use. It is "
        "compared on the stays that have an APACHE score; both models are re-scored on "
        "exactly those stays.",
        df_to_markdown(metric_view(apache, ["label", "predictor"])),
        "### Paired comparison with APACHE IVa",
        f"Each of {N_BOOT} bootstrap resamples draws the same stays for the model and for "
        "APACHE, and records the AUROC difference; the 95% CI is the 2.5th-97.5th percentile "
        "of those differences.",
        df_to_markdown(paired_view(paired)),
        *[f"- {s}" for s in paired_sentences(overall, paired)],
        "## Calibration",
        "![Calibration curves](figures/calibration.png)",
        "Points are deciles of predicted risk. Points above the dashed line mean the "
        "predictor under-estimates risk in that decile; below means over-estimates. "
        "The underlying numbers are the Brier scores in the tables above.",
        "## Label A vs Label B (definitional choice)",
        "Same stays, same features, same folds; only the outcome definition changes. "
        "ICU mortality counts only deaths before ICU discharge, so it has fewer events and "
        "therefore fewer subgroups large enough to interpret.",
        df_to_markdown(label_comparison(overall, subgroups)),
        "## Subgroups",
    ]
    for grouping in [g for g in GROUPINGS if g != "hospitalid"]:
        table = subgroups[subgroups["grouping"] == grouping]
        parts += [
            f"### {GROUPING_TITLES[grouping]}",
            df_to_markdown(metric_view(table, ["group", "label", "predictor"])),
        ]
    parts += [
        "### Hospital ID",
        "Full per-hospital-ID table: [per_hospital.md](per_hospital.md). Summary:",
        df_to_markdown(hospital_summary(subgroups)),
        "## Limitations",
        "- Demo subset of eICU-CRD; results do not generalize and are not clinically valid.",
        "- Ethnicity is a single administrative field with coarse categories and an "
        "'Other/Unknown' group; small groups cannot be evaluated.",
        "- Hospital identifiers are de-identified (PhysioNet says hospital identifiers were "
        "removed); per-hospital results describe hospital IDs.",
        "- Minimal feature set (no diagnosis, GCS, medications, or temperature); models use "
        "default hyperparameters with no tuning.",
        "- Missing region / bed size are reported as an 'Unknown' group.",
    ]
    return "\n\n".join(parts) + "\n"


def per_hospital_markdown(subgroups: pd.DataFrame) -> str:
    """Full per-hospital-ID table (logistic regression and gradient boosting, both labels)."""
    hosp = subgroups[subgroups["grouping"] == "hospitalid"]
    return (
        "\n\n".join(
            [
                "# Per hospital ID results",
                f"Generated by `src/audit/report.py`. Hospital IDs with fewer than {MIN_EVENTS} "
                f"deaths are marked '{TOO_SMALL}'.",
                df_to_markdown(metric_view(hosp, ["group", "label", "predictor"])),
            ]
        )
        + "\n"
    )


def readme_block(overall: pd.DataFrame, apache: pd.DataFrame, paired: pd.DataFrame) -> str:
    """Results tables for the README, built from the same tables as REPORT.md."""
    view = metric_view(overall, ["label", "predictor"]).drop(columns=["note"])
    apache_view = metric_view(apache, ["label", "predictor"]).drop(columns=["note"])
    return "\n\n".join(
        [
            README_START,
            "All stays, pooled out-of-fold predictions (hospital-grouped 5-fold CV):",
            df_to_markdown(view),
            "Restricted to stays with an APACHE IVa prediction for that label (eICU stores "
            "hospital and ICU predictions separately, so n differs by label):",
            df_to_markdown(apache_view),
            f"Paired bootstrap ({N_BOOT} resamples) of the AUROC difference, model minus "
            "APACHE IVa, on those same stays:",
            df_to_markdown(paired_view(paired)),
            README_END,
        ]
    )


def includes_half(lo: float, hi: float) -> bool:
    """True when a 95% CI includes 0.5 (chance-level AUROC)."""
    return bool(lo <= 0.5 <= hi)


def key_findings(overall: pd.DataFrame, subgroups: pd.DataFrame, paired: pd.DataFrame) -> str:
    """Three Key findings bullets for the README, every number read from the tables."""
    label = "label_hosp_mort"
    name = LABELS[label].split(": ")[1]
    o = overall[overall["label"] == label].set_index("predictor")
    old = subgroups[
        (subgroups["grouping"] == "age_band")
        & (subgroups["group"] == OLDEST_BAND)
        & (subgroups["label"] == label)
    ].set_index("predictor")
    lr, gb = old.loc["logistic"], old.loc["hgb"]
    deaths = f"{int(lr['events'])} of {int(o.loc['logistic', 'events'])} in-hospital deaths"
    if includes_half(lr["auroc_lo"], lr["auroc_hi"]) and includes_half(
        gb["auroc_lo"], gb["auroc_hi"]
    ):
        verdict = (
            "both 95% CIs include 0.5, so the models are near chance for the oldest "
            f"patients, who account for {deaths}"
        )
    else:
        verdict = f"at least one 95% CI excludes 0.5; this band accounts for {deaths}"
    first = (
        f"**Age {OLDEST_BAND}: near chance.** For {name} in the {OLDEST_BAND} age band "
        f"({int(lr['n'])} stays), AUROC is "
        f"{fmt(lr['auroc'], lr['auroc_lo'], lr['auroc_hi'])} for logistic regression and "
        f"{fmt(gb['auroc'], gb['auroc_lo'], gb['auroc_hi'])} for gradient boosting; "
        f"{verdict}."
    )
    second = (
        f"**Overall.** Across all {int(o.loc['logistic', 'n'])} stays, {name} AUROC "
        f"is {fmt(*o.loc['logistic', ['auroc', 'auroc_lo', 'auroc_hi']])} for logistic "
        f"regression and {fmt(*o.loc['hgb', ['auroc', 'auroc_lo', 'auroc_hi']])} for "
        "gradient boosting."
    )
    pg = paired[(paired["label"] == label) & (paired["predictor"] == "hgb")].iloc[0]
    excludes = int(((paired["diff_hi"] < 0) | (paired["diff_lo"] > 0)).sum())
    third = (
        f"**APACHE IVa is stronger.** On the same {int(pg['n'])} stays, gradient boosting "
        f"AUROC for {name} is {pg['auroc_model']:.3f} vs {pg['auroc_apache']:.3f} for APACHE "
        f"IVa (difference {pg['diff']:+.3f}, paired 95% CI {pg['diff_lo']:+.3f} to "
        f"{pg['diff_hi']:+.3f}); {excludes} of {len(paired)} model-vs-APACHE comparisons "
        "have a CI that excludes 0."
    )
    bullets = "\n".join(f"- {b}" for b in [first, second, third])
    return "\n\n".join([FINDINGS_START, bullets, FINDINGS_END])


def update_readme(
    block: str, start_marker: str = README_START, end_marker: str = README_END
) -> None:
    """Replace the text between a pair of README markers with block."""
    path = config.ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    start, end = text.index(start_marker), text.index(end_marker) + len(end_marker)
    path.write_text(text[:start] + block + text[end:], encoding="utf-8")


def read_table(path: Path) -> pd.DataFrame:
    """Read a metrics CSV; an empty `note` must stay '' (pandas would read it as NaN)."""
    df = pd.read_csv(path, dtype={"group": str})
    if "note" in df:
        df["note"] = df["note"].fillna("")
    return df


def run() -> None:
    """Write REPORT.md, per_hospital.md and the README findings and results blocks."""
    tables = config.REPORTS_DIR / "tables"
    overall = read_table(tables / "overall.csv")
    apache = read_table(tables / "apache.csv")
    paired = read_table(tables / "apache_paired.csv")
    subgroups = read_table(tables / "subgroups.csv")
    con = duckdb.connect(str(config.PROCESSED_DB), read_only=True)
    flow = con.sql("SELECT * FROM cohort_flow ORDER BY step").df()
    con.close()
    (config.REPORTS_DIR / "REPORT.md").write_text(
        report_markdown(flow, overall, apache, paired, subgroups), encoding="utf-8"
    )
    (config.REPORTS_DIR / "per_hospital.md").write_text(
        per_hospital_markdown(subgroups), encoding="utf-8"
    )
    update_readme(readme_block(overall, apache, paired))
    update_readme(key_findings(overall, subgroups, paired), FINDINGS_START, FINDINGS_END)


if __name__ == "__main__":
    run()
