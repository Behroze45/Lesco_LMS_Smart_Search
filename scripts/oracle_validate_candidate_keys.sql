-- LESCO LMS Oracle Test DB: read-only candidate-key and join verification
-- Run in SQL Developer using the LMS-Test-DB connection.
-- SELECT statements only. No DDL/DML and no sensitive field values are returned.

SET PAGESIZE 100
SET LINESIZE 220
SET FEEDBACK ON

PROMPT 1. Candidate key uniqueness: Cases.CaseId
SELECT
    COUNT(*) AS total_rows,
    COUNT("CaseId") AS non_null_keys,
    COUNT(DISTINCT "CaseId") AS distinct_keys,
    COUNT("CaseId") - COUNT(DISTINCT "CaseId") AS duplicate_key_excess
FROM "Cases";

PROMPT 2. Candidate key uniqueness: AdvocateInformation.AdvocateId
SELECT
    COUNT(*) AS total_rows,
    COUNT("AdvocateId") AS non_null_keys,
    COUNT(DISTINCT "AdvocateId") AS distinct_keys,
    COUNT("AdvocateId") - COUNT(DISTINCT "AdvocateId") AS duplicate_key_excess
FROM "AdvocateInformation";

PROMPT 3. Candidate key uniqueness: CaseProceeding.CaseProceedingId
SELECT
    COUNT(*) AS total_rows,
    COUNT("CaseProceedingId") AS non_null_keys,
    COUNT(DISTINCT "CaseProceedingId") AS distinct_keys,
    COUNT("CaseProceedingId") - COUNT(DISTINCT "CaseProceedingId") AS duplicate_key_excess
FROM "CaseProceeding";

PROMPT 4. Case to advocate relationship coverage and multiplicity
SELECT
    COUNT(*) AS case_rows,
    COUNT(c."AdvocateId") AS non_null_advocate_refs,
    COUNT(a."AdvocateId") AS matched_case_rows,
    SUM(CASE WHEN c."AdvocateId" IS NOT NULL AND a."AdvocateId" IS NULL THEN 1 ELSE 0 END) AS unmatched_case_rows
FROM "Cases" c
LEFT JOIN "AdvocateInformation" a
    ON a."AdvocateId" = c."AdvocateId";

PROMPT 5. Duplicate advocate IDs that could multiply case rows
SELECT
    COUNT(*) AS duplicated_advocate_id_groups,
    NVL(SUM(duplicate_count - 1), 0) AS duplicate_advocate_id_excess
FROM (
    SELECT COUNT(*) AS duplicate_count
    FROM "AdvocateInformation"
    WHERE "AdvocateId" IS NOT NULL
    GROUP BY "AdvocateId"
    HAVING COUNT(*) > 1
);

PROMPT 6. Case proceeding to case relationship coverage
SELECT
    COUNT(*) AS proceeding_rows,
    COUNT(p."CaseId") AS non_null_case_refs,
    COUNT(c."CaseId") AS matched_proceeding_rows,
    SUM(CASE WHEN p."CaseId" IS NOT NULL AND c."CaseId" IS NULL THEN 1 ELSE 0 END) AS unmatched_proceeding_rows
FROM "CaseProceeding" p
LEFT JOIN "Cases" c
    ON c."CaseId" = p."CaseId";

PROMPT 7. Case proceeding rows with no CaseId
SELECT COUNT(*) AS proceedings_without_case_id
FROM "CaseProceeding"
WHERE "CaseId" IS NULL;

PROMPT 8. Confirm no duplicate case IDs in the parent table
SELECT "CaseId", COUNT(*) AS duplicate_count
FROM "Cases"
GROUP BY "CaseId"
HAVING COUNT(*) > 1
FETCH FIRST 20 ROWS ONLY;

PROMPT 9. Confirm no duplicate advocate IDs in the advocate table
SELECT "AdvocateId", COUNT(*) AS duplicate_count
FROM "AdvocateInformation"
GROUP BY "AdvocateId"
HAVING COUNT(*) > 1
FETCH FIRST 20 ROWS ONLY;

PROMPT 10. Confirm no duplicate proceeding IDs in the proceeding table
SELECT "CaseProceedingId", COUNT(*) AS duplicate_count
FROM "CaseProceeding"
GROUP BY "CaseProceedingId"
HAVING COUNT(*) > 1
FETCH FIRST 20 ROWS ONLY;
