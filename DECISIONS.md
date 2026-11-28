# Decisions

Every judgment call in this project, with a one-line reason. Evidence lives in `reports/`.

## Data and time window

| Decision | Choice | Reason |
| --- | --- | --- |
| Feature window | `[0, 1440)` minutes after ICU (unit) admission | "First 24h" as a half-open interval; a value at exactly 1440 belongs to hour 25. |
| Pre-ICU measurements | Excluded (negative offsets dropped) | Features must come from the ICU stay itself, so every stay has the same observation window. |
| Window constant | Set once in `config.WINDOW_MINUTES`, passed to SQL as `getvariable('window_minutes')` | One source of truth, so the SQL and the leakage test can't disagree. |

## Hospital count: PhysioNet says 20 hospitals, the data has 186 distinct hospital IDs

PhysioNet's description of the eICU-CRD Demo v2.0.1 (Abstract and Methods) says it includes
"over 2,500 unit stays selected from 20 of the larger hospitals". The downloaded data contains
**186 distinct `hospitalid` values** (`sql/00b_hospital_counts.sql`, recorded in
`reports/candidate_missingness.md`):

- 2,520 stays, 0 with NULL `hospitalid`; all 186 ids exist in `hospital.csv` (which has exactly 186 rows).
- `hospitalid` is internally consistent: 0 hospitalizations and 0 wards span two hospitalids.
- No hospital has more than 40 stays; the 20 largest hold only 442 of 2,520 stays, so the data
  cannot be "20 hospitals" under any reading.
- A provisional cohort (first stay, adult, ICU stay >= 24h) still spans all 186 distinct hospital IDs under
  two different first-stay tie-breaks. This is re-checked against the real cohort in Checkpoint 1.

**Choice:** report "186 distinct hospital IDs" (never "186 hospitals"), cite PhysioNet's wording, and state the mismatch.
**Reason:** every number in this project comes from the data, but PhysioNet also says hospital identifiers were de-identified, so the data shows 186 consistent IDs, not that they are 186 physical hospitals.
**Guard:** `tests/test_raw_data.py::test_raw_hospital_count_matches_documented` asserts 186 by two
independent methods (DuckDB SQL and pandas on the raw CSV). It fails if the download changes.

## Features (from `reports/candidate_missingness.md`, pre-cohort, stays >= 24h)

| Decision | Choice | Reason |
| --- | --- | --- |
| Vitals kept | heart rate, resp rate, SpO2, non-invasive MAP (min/max/mean) | Each is missing in at most 11.4% of stays. |
| Labs kept | creatinine, BUN, sodium, potassium, chloride, bicarbonate, glucose, calcium, WBC, Hgb, Hct, platelets (min/max/mean) | Each is missing in at most 15.9% of stays. |
| MAP source | Non-invasive (cuff) only; invasive `systemicmean` dropped | Invasive MAP is missing in 81.7% of stays and mostly signals "had an arterial line", not blood pressure. |
| Anion gap | Dropped | It is mostly sodium - (chloride + bicarbonate), all three already features; 30.1% missing. |
| Temperature | Dropped | 92.4% missing in `vitalPeriodic`; most eICU sites chart it in `nurseCharting`, and recovering it from there is out of scope (README "Next steps"). |
| Lactate | Value (min/max/mean) **plus** a `lactate_measured` yes/no indicator | 77.4% missing, but the missingness is informative: clinicians order lactate when they suspect shock or sepsis, so "was it measured" carries real signal. The indicator makes that explicit rather than hiding it inside imputation. |
| Sparse labs (albumin, bilirubin, pH, INR) | Dropped | Missing in 52-69% of stays; not in the agreed core set. |

## Subgroups

| Decision | Choice | Reason |
| --- | --- | --- |
| Hospital-level groupings | Region and bed-size category, in addition to per hospital ID | About 13 stays per hospital ID means almost every per-hospital row is "too small"; region and bed size pool hospital IDs into groups big enough to read. |
| Missing region / bed size | Reported as its own "Unknown" group, not dropped | Pre-cohort, region is missing for 18 hospital IDs (8.3% of stays) and bed size for 28 (13.7%); dropping those rows would change the population quietly. |
| Per-hospital table | Kept, with "too small to interpret" flags | Showing that per-hospital performance can't be estimated from demo data is itself a result. |

## Evaluation design

| Decision | Choice | Reason |
| --- | --- | --- |
| Split | `GroupKFold(n_splits=5)` grouped by `hospitalid`; out-of-fold predictions pooled | Every stay is predicted by a model that never saw its hospital, and all stays (not one 20% holdout) feed the metrics, which matters with few deaths. |
| What metrics describe | The modelling *procedure*, not one fitted model | Pooled predictions come from 5 different models; fold-to-fold calibration differences can blur pooled AUROC/Brier. Stated in the report. |
| Metrics on pooled predictions | Overall, subgroup and per-hospital, each with 1,000-sample bootstrap 95% CIs | One consistent set of predictions behind every number. |

## Environment

| Decision | Choice | Reason |
| --- | --- | --- |
| Version pinning | Direct dependencies pinned in `requirements.txt`; transitive ones resolved by pip | scipy 1.18 dropped Python 3.11, so no single scipy pin works on both CI versions (3.11, 3.14). |
| DuckDB 2.0 API | Use `.fetchall()`, never `.fetchone()`, on relations | DuckDB 2.0 removed `fetchone()` from relation objects. |

## Problems caught

Format: what broke / how it was caught / the fix. Entries caught by a validation test are marked **[test]**.

| What broke | How it was caught | Fix |
| --- | --- | --- |
| A candidate feature with zero values in the window would have dropped out of the missingness table instead of showing 100% missing. | Code review of the first draft of `00_candidate_missingness.sql` (not a test). | Drive the query from an explicit candidate list with `LEFT JOIN` + `coalesce(..., 0)`. |
| Hospital counts rendered as `186.0`: `sum()` returns HUGEINT, which widened the whole UNION column, and pandas converts HUGEINT to float. | Reading the generated report (not a test). | `CAST(sum(n) AS BIGINT)` in `00b_hospital_counts.sql`. |
