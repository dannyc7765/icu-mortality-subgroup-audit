# Dashboard data

Tidy CSVs for a hand-built Power BI report. Build steps are in [BUILD.md](BUILD.md).

## Where the numbers come from

`export_csvs.py` reshapes results the pipeline has already written. It **computes no metrics**:
it renames columns, swaps code names for display names, and drops columns the dashboard doesn't use.

| Output (`dashboard/data/`) | Source |
| --- | --- |
| `overall_auroc.csv` | `reports/tables/overall.csv` |
| `subgroup_auroc.csv` | `reports/tables/subgroups.csv` |
| `apache_auroc.csv` | `reports/tables/apache.csv` |
| `apache_paired_diff.csv` | `reports/tables/apache_paired.csv` |
| `cohort_flow.csv` | `reports/cohort_flow.md` (the cohort flow is only written as markdown; the script parses that table) |

To regenerate:

```
python run_all.py
python dashboard/export_csvs.py
```

All metrics are calculated on pooled out-of-fold predictions from 5-fold GroupKFold, grouped by
hospital ID. CIs are 95% percentile bootstrap intervals from 1000 resamples of stays. See
`DECISIONS.md` and `reports/REPORT.md`.

## Shared columns

| Column | Meaning |
| --- | --- |
| `label` | Mortality definition: `A: in-hospital mortality` or `B: ICU mortality`. |
| `model` | `Logistic regression`, `Gradient boosting`, or (APACHE files only) `APACHE IVa`. |
| `bar_label` | `label` and `model` joined with ` \| `, used as one axis label per bar on the Overview page. |
| `n` | ICU stays in that row. |
| `events` | Deaths in that row under that mortality definition. |
| `auroc` | Area under the ROC curve. |
| `auroc_lo`, `auroc_hi` | 95% bootstrap CI for `auroc`. Blank where no CI was computed. |

## Files

### `cohort_flow.csv` (7 rows)

One row per exclusion step, applied in order.

| Column | Meaning |
| --- | --- |
| `step` | 0 = starting point, then each rule in order. |
| `rule` | The inclusion rule applied at this step. |
| `stays` | ICU stays remaining after this step. |
| `stays_removed` | Stays dropped by this step. |
| `hospital_ids` | Distinct hospital IDs remaining. |
| `reason` | Why the rule exists. |

### `overall_auroc.csv` (4 rows)

AUROC with 95% CI on the full cohort, for each mortality definition × model.
Columns: `bar_label, label, model, n, events, auroc, auroc_lo, auroc_hi`.

### `apache_auroc.csv` (6 rows)

AUROC with 95% CI for APACHE IVa and both models, computed **only on stays that have an APACHE
IVa prediction**. That is fewer stays than the full cohort (see `n`), so don't compare these
numbers directly with `overall_auroc.csv`.
Columns: `bar_label, label, model, n, events, auroc, auroc_lo, auroc_hi`.

### `apache_paired_diff.csv` (4 rows)

Paired comparison of each model against APACHE IVa on the same stays.

| Column | Meaning |
| --- | --- |
| `auroc_model` | Model AUROC on the APACHE subset. |
| `auroc_apache` | APACHE IVa AUROC on the same stays. |
| `auroc_diff` | `auroc_model − auroc_apache`. Negative means the model ranks worse than APACHE. |
| `auroc_diff_lo`, `auroc_diff_hi` | Paired 95% bootstrap CI for the difference. If it excludes 0, the difference is distinguishable from zero. |

Plus `bar_label, label, model, n, events`.

### `subgroup_auroc.csv` (832 rows)

AUROC per subgroup, one row per grouping × group × mortality definition × model.

| Column | Meaning |
| --- | --- |
| `grouping` | The attribute the cohort was split by: Sex, Age band, Ethnicity (as recorded in eICU), Hospital region, Hospital bed-size category, Hospital ID. |
| `group` | The value within that grouping (e.g. `Female`, `65-79`, a hospital ID). Always text. |
| `too_few_events` | `True` when the group has fewer than 20 deaths. These rows have **no CI**, and their AUROC should not be interpreted. It matches the "too small to interpret" note in `REPORT.md`. |
| `auroc` | **Blank** when the group has no deaths (or no survivors), because AUROC is undefined. 478 rows, all hospital IDs, are blank this way; 4 more are blank in the ethnicity grouping. |

Plus `label, model, n, events, auroc_lo, auroc_hi`.

Rows per grouping: Hospital ID makes up 744 of the 832 rows (186 distinct hospital IDs × 4), and
every one of those rows is flagged `too_few_events`. Filter by `grouping` before charting.
