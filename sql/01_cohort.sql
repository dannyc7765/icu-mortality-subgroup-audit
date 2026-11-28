-- Cohort: first ICU stay per patient, adult, ICU stay >= 24h, labels recorded and consistent.
-- Creates three tables: stay_criteria (one row per raw stay, one boolean per rule),
-- cohort_flow (stays remaining after each rule, applied in order), cohort (final stays).

-- 1. One row per raw ICU stay with each inclusion rule as a boolean.
CREATE OR REPLACE TABLE stay_criteria AS
WITH ranked AS (
    SELECT p.*,
           -- eICU has no real dates. hospitaldischargeyear orders hospitalizations,
           -- unitvisitnumber orders ICU stays within one; patientunitstayid breaks ties
           -- so the choice is deterministic (see DECISIONS.md).
           row_number() OVER (
               PARTITION BY uniquepid
               ORDER BY hospitaldischargeyear, unitvisitnumber, patientunitstayid
           ) AS stay_rank,
           -- age is text: '> 89' for ages 90+ (HIPAA), '' / NULL when unknown.
           CASE WHEN trim(CAST(age AS VARCHAR)) = '> 89' THEN 90
                ELSE TRY_CAST(age AS INTEGER) END AS age_years
    FROM patient p
)
SELECT patientunitstayid,
       uniquepid,
       hospitalid,
       age_years,
       stay_rank = 1                                                AS is_first_stay,
       age_years IS NOT NULL                                        AS age_known,
       coalesce(age_years >= 18, false)                             AS is_adult,
       coalesce(unitdischargeoffset >= getvariable('window_minutes'), false)
                                                                    AS stay_ge_window,
       coalesce(hospitaldischargestatus IN ('Alive', 'Expired')
                AND unitdischargestatus IN ('Alive', 'Expired'), false)
                                                                    AS labels_known,
       -- Died in the ICU but discharged from hospital alive is impossible; found by
       -- tests/test_plausibility.py::test_icu_death_implies_hospital_death (DECISIONS.md).
       NOT (unitdischargestatus = 'Expired' AND hospitaldischargestatus = 'Alive')
           IS TRUE                                                  AS labels_consistent
FROM ranked;

-- 2. Exclusion flow: each step applies its rule on top of all earlier ones.
CREATE OR REPLACE TABLE cohort_flow AS
WITH steps AS (
    SELECT 0 AS step, 'All ICU stays in the demo' AS rule,
           count(*) AS stays, count(DISTINCT hospitalid) AS hospital_ids
    FROM stay_criteria
    UNION ALL
    SELECT 1, 'First ICU stay per patient',
           count(*), count(DISTINCT hospitalid)
    FROM stay_criteria WHERE is_first_stay
    UNION ALL
    SELECT 2, 'Age recorded',
           count(*), count(DISTINCT hospitalid)
    FROM stay_criteria WHERE is_first_stay AND age_known
    UNION ALL
    SELECT 3, 'Age >= 18',
           count(*), count(DISTINCT hospitalid)
    FROM stay_criteria WHERE is_first_stay AND age_known AND is_adult
    UNION ALL
    SELECT 4, 'ICU stay >= 24 hours',
           count(*), count(DISTINCT hospitalid)
    FROM stay_criteria WHERE is_first_stay AND age_known AND is_adult AND stay_ge_window
    UNION ALL
    SELECT 5, 'Hospital and ICU discharge status recorded',
           count(*), count(DISTINCT hospitalid)
    FROM stay_criteria
    WHERE is_first_stay AND age_known AND is_adult AND stay_ge_window AND labels_known
    UNION ALL
    SELECT 6, 'ICU and hospital discharge status consistent',
           count(*), count(DISTINCT hospitalid)
    FROM stay_criteria
    WHERE is_first_stay AND age_known AND is_adult AND stay_ge_window AND labels_known
      AND labels_consistent
)
SELECT step, rule, stays,
       coalesce(lag(stays) OVER (ORDER BY step) - stays, 0) AS stays_removed,
       hospital_ids
FROM steps
ORDER BY step;

-- 3. Final cohort with demographics and hospital attributes (NULL -> 'Unknown').
CREATE OR REPLACE TABLE cohort AS
SELECT p.patientunitstayid,
       p.uniquepid,
       p.hospitalid,
       c.age_years,
       CAST(p.age AS VARCHAR)                                   AS age_raw,
       coalesce(p.gender, 'Unknown')                            AS sex,
       coalesce(p.ethnicity, 'Other/Unknown')                   AS ethnicity,
       coalesce(p.unitadmitsource, 'Unknown')                   AS admit_source,
       coalesce(h.region, 'Unknown')                            AS region,
       coalesce(h.numbedscategory, 'Unknown')                   AS bed_size,
       p.unitdischargeoffset                                    AS icu_los_minutes,
       (p.hospitaldischargestatus = 'Expired')::INTEGER         AS label_hosp_mort,
       (p.unitdischargestatus = 'Expired')::INTEGER             AS label_icu_mort
FROM stay_criteria c
JOIN patient p USING (patientunitstayid)
LEFT JOIN hospital h ON h.hospitalid = p.hospitalid
WHERE c.is_first_stay AND c.age_known AND c.is_adult AND c.stay_ge_window AND c.labels_known
  AND c.labels_consistent;
