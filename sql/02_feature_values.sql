-- Every candidate measurement for cohort stays inside [0, window_minutes), in long format
-- (one row per stay x feature x measurement). Keeping the offset lets the leakage test
-- check every row. Needs `cohort`, plus `feature_map` and `plausible_ranges` (from config.py).

-- 1. All in-window, non-null measurements for cohort stays, before range cleaning.
CREATE OR REPLACE TEMP TABLE window_values AS
WITH vitals_p AS (
    SELECT patientunitstayid, observationoffset AS offset_min, feature, value
    FROM (
        SELECT patientunitstayid, observationoffset,
               CAST(heartrate AS DOUBLE)   AS heart_rate,
               CAST(respiration AS DOUBLE) AS resp_rate,
               CAST(sao2 AS DOUBLE)        AS spo2
        FROM vitalperiodic
    ) UNPIVOT (value FOR feature IN (heart_rate, resp_rate, spo2))
),
vitals_a AS (
    SELECT patientunitstayid, observationoffset AS offset_min,
           'map_noninvasive' AS feature, CAST(noninvasivemean AS DOUBLE) AS value
    FROM vitalaperiodic
),
labs AS (
    SELECT l.patientunitstayid, l.labresultoffset AS offset_min,
           m.feature, CAST(l.labresult AS DOUBLE) AS value
    FROM lab l
    JOIN feature_map m ON m.source = 'lab' AND m.labname = l.labname
),
all_values AS (
    SELECT * FROM vitals_p
    UNION ALL SELECT * FROM vitals_a
    UNION ALL SELECT * FROM labs
)
SELECT v.patientunitstayid, v.feature, v.offset_min, v.value
FROM all_values v
JOIN cohort c USING (patientunitstayid)
WHERE v.value IS NOT NULL
  AND v.offset_min >= 0
  AND v.offset_min < getvariable('window_minutes');

-- 2. How many values each plausibility range removes (reported in feature_missingness.md).
--    Found by tests/test_plausibility.py::test_values_in_plausible_range (DECISIONS.md).
CREATE OR REPLACE TABLE cleaning_log AS
SELECT r.feature, r.lo, r.hi,
       count(w.value) FILTER (WHERE w.value < r.lo OR w.value > r.hi) AS values_removed,
       count(DISTINCT w.patientunitstayid) FILTER (WHERE w.value < r.lo OR w.value > r.hi)
           AS stays_affected,
       count(w.value) AS values_in_window
FROM plausible_ranges r
LEFT JOIN window_values w USING (feature)
GROUP BY r.feature, r.lo, r.hi;

-- 3. Cleaned measurements: only values inside their plausible range.
CREATE OR REPLACE TABLE feature_values AS
SELECT w.*
FROM window_values w
JOIN plausible_ranges r USING (feature)
WHERE w.value BETWEEN r.lo AND r.hi;

-- 4. Per stay x feature summary; pivoted to one row per stay in Python (extract.py).
CREATE OR REPLACE TABLE feature_summary AS
SELECT patientunitstayid, feature,
       min(value) AS "min", max(value) AS "max", avg(value) AS "mean", count(*) AS n
FROM feature_values
GROUP BY patientunitstayid, feature;
