-- Hospital identifier checks on the raw patient table (all stays, pre-cohort).
-- PhysioNet's description says "selected from 20 of the larger hospitals"; this counts
-- what the data actually contains and checks hospitalid behaves like a real identifier.

SELECT 'distinct hospitalid in patient' AS check_name,
       count(DISTINCT hospitalid) AS value
FROM patient
UNION ALL
SELECT 'stays with NULL hospitalid', count(*) FILTER (WHERE hospitalid IS NULL)
FROM patient
UNION ALL
SELECT 'hospitalids in patient missing from hospital table', count(DISTINCT hospitalid)
FROM patient WHERE hospitalid NOT IN (SELECT hospitalid FROM hospital)
UNION ALL
SELECT 'rows in hospital table', count(*)
FROM hospital
UNION ALL  -- one hospitalization (health-system stay) should never span two hospitals
SELECT 'hospitalizations spanning >1 hospitalid', count(*)
FROM (SELECT patienthealthsystemstayid FROM patient
      GROUP BY 1 HAVING count(DISTINCT hospitalid) > 1)
UNION ALL  -- a ward should belong to exactly one hospital
SELECT 'wards spanning >1 hospitalid', count(*)
FROM (SELECT wardid FROM patient GROUP BY 1 HAVING count(DISTINCT hospitalid) > 1)
UNION ALL
SELECT 'max stays in any one hospital ID', max(n)
FROM (SELECT count(*) AS n FROM patient GROUP BY hospitalid)
UNION ALL
-- sum() returns HUGEINT; cast so the whole column stays BIGINT (else pandas shows 186.0)
SELECT 'stays in the 20 largest hospital IDs', CAST(sum(n) AS BIGINT)
FROM (SELECT count(*) AS n FROM patient GROUP BY hospitalid ORDER BY n DESC LIMIT 20);
