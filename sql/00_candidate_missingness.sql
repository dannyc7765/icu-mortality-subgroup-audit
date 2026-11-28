-- Exploration (run BEFORE choosing features): for each candidate feature, how many
-- ICU stays have at least one non-null value in [0, window_minutes) after unit admission?
-- Denominators are shown two ways, both PRE-cohort:
--   all_stays   = every stay in patient
--   stays_ge24h = stays whose ICU stay lasted >= window_minutes (closer to the final cohort)
-- Driven by an explicit candidate list + LEFT JOIN, so a feature with zero values
-- still appears (as 100% missing) instead of silently dropping out.

WITH
candidates(feature, source) AS (
    VALUES
        ('heart_rate',      'vitalPeriodic.heartrate'),
        ('resp_rate',       'vitalPeriodic.respiration'),
        ('spo2',            'vitalPeriodic.sao2'),
        ('temperature',     'vitalPeriodic.temperature'),
        ('map_invasive',    'vitalPeriodic.systemicmean'),
        ('map_noninvasive', 'vitalAperiodic.noninvasivemean'),
        ('creatinine',      'lab'), ('BUN', 'lab'), ('sodium', 'lab'),
        ('potassium',       'lab'), ('chloride', 'lab'), ('bicarbonate', 'lab'),
        ('glucose',         'lab'), ('calcium', 'lab'), ('WBC x 1000', 'lab'),
        ('Hgb',             'lab'), ('Hct', 'lab'), ('platelets x 1000', 'lab'),
        ('albumin',         'lab'), ('total bilirubin', 'lab'), ('lactate', 'lab'),
        ('pH',              'lab'), ('PT - INR', 'lab'), ('anion gap', 'lab')
),
vitals_p AS (  -- 5-minute periodic vitals, unpivoted to (stay, feature, value)
    SELECT patientunitstayid, feature, value
    FROM (
        SELECT patientunitstayid,
               CAST(heartrate AS DOUBLE)    AS heart_rate,
               CAST(respiration AS DOUBLE)  AS resp_rate,
               CAST(sao2 AS DOUBLE)         AS spo2,
               temperature                  AS temperature,
               CAST(systemicmean AS DOUBLE) AS map_invasive
        FROM vitalperiodic
        WHERE observationoffset >= 0
          AND observationoffset < getvariable('window_minutes')
    ) UNPIVOT (value FOR feature IN (heart_rate, resp_rate, spo2, temperature, map_invasive))
),
vitals_a AS (  -- intermittent (cuff) blood pressure
    SELECT patientunitstayid, 'map_noninvasive' AS feature,
           CAST(noninvasivemean AS DOUBLE) AS value
    FROM vitalaperiodic
    WHERE observationoffset >= 0
      AND observationoffset < getvariable('window_minutes')
),
labs AS (  -- lab names exactly as they appear in lab.labname
    SELECT patientunitstayid, labname AS feature, labresult AS value
    FROM lab
    WHERE labresultoffset >= 0
      AND labresultoffset < getvariable('window_minutes')
      AND labname IN (SELECT feature FROM candidates WHERE source = 'lab')
),
all_values AS (
    SELECT * FROM vitals_p
    UNION ALL SELECT * FROM vitals_a
    UNION ALL SELECT * FROM labs
),
coverage AS (  -- stays with >= 1 non-null value, overall and among >=24h stays
    SELECT v.feature,
           count(DISTINCT v.patientunitstayid) AS n_all,
           count(DISTINCT v.patientunitstayid) FILTER (
               WHERE p.unitdischargeoffset >= getvariable('window_minutes')) AS n_ge24h
    FROM all_values v
    JOIN patient p USING (patientunitstayid)
    WHERE v.value IS NOT NULL
    GROUP BY v.feature
),
denoms AS (
    SELECT count(*) AS all_stays,
           count(*) FILTER (WHERE unitdischargeoffset >= getvariable('window_minutes'))
               AS stays_ge24h
    FROM patient
)
SELECT k.feature,
       k.source,
       coalesce(c.n_ge24h, 0)                                         AS n_ge24h,
       d.stays_ge24h,
       round(100.0 * (1 - coalesce(c.n_ge24h, 0) / d.stays_ge24h), 1) AS pct_missing_ge24h,
       coalesce(c.n_all, 0)                                           AS n_all,
       d.all_stays,
       round(100.0 * (1 - coalesce(c.n_all, 0) / d.all_stays), 1)     AS pct_missing_all
FROM candidates k
LEFT JOIN coverage c USING (feature)
CROSS JOIN denoms d
ORDER BY pct_missing_ge24h, k.feature;
