-- APACHE IVa predicted mortality for cohort stays (baseline). eICU stores -1 when the
-- score could not be computed; those become NULL. Stays without a row also stay NULL.

CREATE OR REPLACE TABLE apache AS
SELECT c.patientunitstayid,
       CASE WHEN a.predictedhospitalmortality >= 0 THEN a.predictedhospitalmortality END
           AS apache_pred_hosp_mort,
       CASE WHEN a.predictedicumortality >= 0 THEN a.predictedicumortality END
           AS apache_pred_icu_mort
FROM cohort c
LEFT JOIN apachepatientresult a
       ON a.patientunitstayid = c.patientunitstayid AND a.apacheversion = 'IVa';
