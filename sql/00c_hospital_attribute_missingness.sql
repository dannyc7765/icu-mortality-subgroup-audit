-- Missingness of hospital-level grouping attributes (region, bed-size category),
-- counted per hospital and per stay (a hospital's NULL affects all its stays). Pre-cohort.

WITH stays AS (
    SELECT p.patientunitstayid, h.hospitalid, h.region, h.numbedscategory
    FROM patient p
    JOIN hospital h USING (hospitalid)
)
SELECT 'region' AS attribute,
       count(DISTINCT hospitalid) FILTER (WHERE region IS NULL) AS hospital_ids_missing,
       count(DISTINCT hospitalid)                                AS hospital_ids,
       count(*) FILTER (WHERE region IS NULL)                    AS stays_missing,
       count(*)                                                  AS stays,
       round(100.0 * count(*) FILTER (WHERE region IS NULL) / count(*), 1) AS pct_stays_missing
FROM stays
UNION ALL
SELECT 'numbedscategory',
       count(DISTINCT hospitalid) FILTER (WHERE numbedscategory IS NULL),
       count(DISTINCT hospitalid),
       count(*) FILTER (WHERE numbedscategory IS NULL),
       count(*),
       round(100.0 * count(*) FILTER (WHERE numbedscategory IS NULL) / count(*), 1)
FROM stays;
