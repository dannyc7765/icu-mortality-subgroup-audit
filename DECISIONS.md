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
- No hospital ID has more than 40 stays; the 20 largest hold only 442 of 2,520 stays, so the data
  cannot be "20 hospitals" under any reading.
- The final cohort (`reports/cohort_flow.md`) still spans all 186 distinct hospital IDs.

**Choice:** report "186 distinct hospital IDs" (never "186 hospitals"), cite PhysioNet's wording, and state the mismatch.
**Reason:** every number in this project comes from the data, but PhysioNet also says hospital identifiers were de-identified, so the data shows 186 consistent IDs, not that they are 186 physical hospitals.
**Guard:** `tests/test_raw_data.py::test_raw_hospital_count_matches_documented` asserts 186 by two
independent methods (DuckDB SQL and pandas on the raw CSV);
`tests/test_extraction.py::test_real_cohort_hospital_count` asserts 186 after cohort filters.

## Cohort (`sql/01_cohort.sql`, flow in `reports/cohort_flow.md`)

| Decision | Choice | Reason |
| --- | --- | --- |
| "First ICU stay" ordering | Per `uniquepid`, order by `hospitaldischargeyear`, then `unitvisitnumber`, then `patientunitstayid` | eICU has no real dates; year orders hospitalizations, unitvisitnumber orders stays within one, and the id makes ties deterministic. Two tie-breaks tried pre-cohort changed the cohort by 2 stays. |
| Order of rules | First stay is chosen **before** the 24h rule | A patient whose first stay was short is excluded, not replaced by a later stay; picking "first stay that lasted 24h" would select sicker readmissions. Fixture P06 tests this. |
| Age `'> 89'` | Recoded to 90 | eICU masks ages over 89 (HIPAA); 90 is the conventional floor value. Test checks every `'> 89'` became 90. |
| Blank age | Excluded (own flow step) | Needed for the adult rule and as a feature; 3 stays at that step. |
| ICU stay length | `unitdischargeoffset >= 1440` | Features need a full 24h window, and nobody dies inside the feature window. |
| Missing discharge status | Excluded (own flow step) | Both labels are needed to compare A vs B on identical stays. |
| ICU death + hospital "Alive" | Excluded (own flow step) | Contradictory; the data can't say which field is wrong. See "Problems caught". |
| Missing sex / ethnicity / admit source / region / bed size | Coded as `'Unknown'` (ethnicity: `'Other/Unknown'`, eICU's own category) | Dropping them would change the population quietly; counts in `reports/feature_missingness.md`. |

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
| Plausibility cleaning | Values outside `config.PLAUSIBLE_RANGES` dropped before aggregation; counts in `reports/feature_missingness.md` | Ranges were set before looking at the data and are wide on purpose: they remove recording errors (0 = "no reading"), not real extremes. Not widened after the fact, so one WBC of 469.8 (possible in leukaemia) is lost. |
| Admission source | `unitadmitsource` (ICU admission source), one-hot with categories < 20 stays pooled | "Admission source" for an ICU model is where the patient came into the ICU from. |

## Models (`src/audit/models.py`)

| Decision | Choice | Reason |
| --- | --- | --- |
| Logistic regression | Median imputation + missingness indicators + standardization, default L2 penalty | As specified; indicators let the model use "not measured" instead of pretending the median was observed. Min/max/mean of one feature share an indicator pattern; L2 handles the collinearity. |
| Gradient boosting | `HistGradientBoostingClassifier`, defaults, `random_state=2026`; NaN passed through | It handles missing values natively, so no imputation is needed. |
| Hyperparameters | Defaults, no tuning | Tuning needs nested CV to avoid tuning on the evaluation folds; out of scope for minimum scope. Default boosting turned out over-confident (calibration plot); logged, not "fixed" after seeing results. |
| APACHE baseline | APACHE IVa (not IV); `-1` treated as missing; evaluated only on stays with a score, with both models re-scored on the same stays | IVa is the newer recalibration; comparing on identical stays keeps it fair. |

## Subgroups

| Decision | Choice | Reason |
| --- | --- | --- |
| Hospital-level groupings | Region and bed-size category, in addition to per hospital ID | About 13 stays per hospital ID means almost every per-hospital row is "too small"; region and bed size pool hospital IDs into groups big enough to read. |
| Missing region / bed size | Reported as its own "Unknown" group, not dropped | Pre-cohort, region is missing for 18 hospital IDs (8.3% of stays) and bed size for 28 (13.7%); dropping those rows would change the population quietly. |
| Per-hospital table | Kept, with "too small to interpret" flags, in `reports/per_hospital.md` | Showing that per-hospital performance can't be estimated from demo data is itself a result. |
| Age bands | 18-44, 45-64, 65-79, 80+ | Conventional clinical bands; 80+ includes the recoded 90s. |
| "Too small" rule | < 20 deaths in the group: point estimates shown, no CI computed, row marked | As specified; bootstrap CIs on a handful of events are unstable and invite over-reading. |

## Evaluation design

| Decision | Choice | Reason |
| --- | --- | --- |
| Split | `GroupKFold(n_splits=5)` grouped by `hospitalid`; out-of-fold predictions pooled | Every stay is predicted by a model that never saw its hospital, and all stays (not one 20% holdout) feed the metrics, which matters with few deaths. |
| What metrics describe | The modelling *procedure*, not one fitted model | Pooled predictions come from 5 different models; fold-to-fold calibration differences can blur pooled AUROC/Brier. Stated in the report. |
| Metrics on pooled predictions | Overall, subgroup and per-hospital, each with 1,000-sample bootstrap 95% CIs (percentile) | One consistent set of predictions behind every number. Resamples with only one class are skipped. |
| Same resamples for every predictor | Bootstrap seed fixed per call | Model comparisons within a group use identical resamples. |
| Model vs APACHE IVa | Both models re-scored on exactly the stays with an APACHE score; paired bootstrap (1,000 resamples, same stays for both predictors in each resample) of the AUROC difference, percentile 95% CI | Comparing two separate CIs for overlap is not a test of the difference and ignores that both predictors are scored on the same patients; the paired difference is. |
| Other comparisons | Not formally tested (LR vs GB, subgroups, Label A vs B); no p-values | Minimum scope; stated in the report. |

## Environment

| Decision | Choice | Reason |
| --- | --- | --- |
| Version pinning | Direct dependencies pinned in `requirements.txt`; transitive ones resolved by pip | scipy 1.18 dropped Python 3.11, so no single scipy pin works on both CI versions (3.11, 3.14). |
| DuckDB 2.0 API | Use `.fetchall()`, never `.fetchone()`, on relations | DuckDB 2.0 removed `fetchone()` from relation objects. |
| CI data | Synthetic fixtures in `tests/fixtures/raw/` (plain CSV in eICU schema); real-data tests skip when `data/` is absent | Real data is never committed or uploaded; each fixture stay is planted to exercise one rule. |

## Problems caught

Format: what broke / how it was caught / the fix. Labels:
**[test]** = a validation test written *before* the problem was known failed on it;
**[review, then test]** = found by inspecting the data or output first, with a test written afterwards that confirmed it and now guards it;
**[review]** = found by reading code or output; no test caught it.

| What broke | How it was caught | Fix |
| --- | --- | --- |
| **[test]** 2,930 implausible values inside the window (total from `cleaning_log`): resp rate 0-2 or > 80 (2,378 values, 174 stays), SpO2 below 50 (491 values, 28 stays, lowest 0), heart rate below 20 (36 values, 17 stays, lowest 0), cuff MAP below 20 (23 values, 12 stays, lowest 0), one bicarbonate of 77 and one WBC of 469.8. Zeros would have dragged every `_min` feature down. | The ranges in `config.PLAUSIBLE_RANGES` were set before any value distributions were inspected. `tests/test_plausibility.py::test_values_in_plausible_range` then failed for 6 features on the real data, with per-feature counts in the failure messages. The per-stay breakdown came from a follow-up query. | `sql/02_feature_values.sql` drops values outside the ranges and records counts in `cleaning_log`; fixture stay 401 plants a heart rate of 0. |
| **[review, then test]** 3 cohort stays recorded ICU death (`unitdischargestatus = 'Expired'`) but hospital discharge `'Alive'` (5 such stays in the raw data). Label B would have counted deaths that Label A missed. | Found first by an exploratory query of raw category values (5 raw stays), before any label test existed. `tests/test_plausibility.py::test_icu_death_implies_hospital_death` was written afterwards and failed on the real cohort: "3 stays: ICU death but hospital discharge 'Alive'". | New flow step 6 in `sql/01_cohort.sql` excludes contradictory stays; fixture stay 1101 plants the case so CI keeps checking it. |
| **[review]** A candidate feature with zero values in the window would have dropped out of the missingness table instead of showing 100% missing. | Code review of the first draft of `00_candidate_missingness.sql`. | Drive the query from an explicit candidate list with `LEFT JOIN` + `coalesce(..., 0)`. |
| **[review, then test]** REPORT.md said "0 of 22" subgroups were interpretable for both labels; the true counts are 12 (A) and 5 (B). An empty `note` written to CSV is read back by pandas as NaN, so `note == ''` never matched. | Reading the generated report against its own subgroup tables. | `report.read_table` restores `''`; regression test `test_interpretable_count_survives_csv_round_trip` now guards it. |
| **[review]** Hospital counts rendered as `186.0`: `sum()` returns HUGEINT, which widened the whole UNION column, and pandas converts HUGEINT to float. | Reading the generated report. | `CAST(sum(n) AS BIGINT)` in `00b_hospital_counts.sql`. |
