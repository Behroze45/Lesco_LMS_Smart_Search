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


PROMPT 11. Candidate key uniqueness: AdvocatePayments.PaymentId
SELECT COUNT(*) AS total_rows, COUNT("PaymentId") AS non_null_keys,
       COUNT(DISTINCT "PaymentId") AS distinct_keys,
       COUNT("PaymentId") - COUNT(DISTINCT "PaymentId") AS duplicate_key_excess
FROM "AdvocatePayments";

PROMPT 12. Candidate key uniqueness: CASES.CASEID (separate uppercase object)
SELECT COUNT(*) AS total_rows, COUNT("CASEID") AS non_null_keys,
       COUNT(DISTINCT "CASEID") AS distinct_keys,
       COUNT("CASEID") - COUNT(DISTINCT "CASEID") AS duplicate_key_excess
FROM "CASES";

PROMPT 13. Candidate key uniqueness: CaseAttachments.AttachmentId
SELECT COUNT(*) AS total_rows, COUNT("AttachmentId") AS non_null_keys,
       COUNT(DISTINCT "AttachmentId") AS distinct_keys,
       COUNT("AttachmentId") - COUNT(DISTINCT "AttachmentId") AS duplicate_key_excess
FROM "CaseAttachments";

PROMPT 14. Candidate key uniqueness: CounselEngagements.EngagementId
SELECT COUNT(*) AS total_rows, COUNT("EngagementId") AS non_null_keys,
       COUNT(DISTINCT "EngagementId") AS distinct_keys,
       COUNT("EngagementId") - COUNT(DISTINCT "EngagementId") AS duplicate_key_excess
FROM "CounselEngagements";

PROMPT 15. Candidate key uniqueness: DirectionCaseActions.ActionId
SELECT COUNT(*) AS total_rows, COUNT("ActionId") AS non_null_keys,
       COUNT(DISTINCT "ActionId") AS distinct_keys,
       COUNT("ActionId") - COUNT(DISTINCT "ActionId") AS duplicate_key_excess
FROM "DirectionCaseActions";

PROMPT 16. Candidate key uniqueness: DirectionCases.DirectionCaseId
SELECT COUNT(*) AS total_rows, COUNT("DirectionCaseId") AS non_null_keys,
       COUNT(DISTINCT "DirectionCaseId") AS distinct_keys,
       COUNT("DirectionCaseId") - COUNT(DISTINCT "DirectionCaseId") AS duplicate_key_excess
FROM "DirectionCases";

PROMPT 17. Candidate key uniqueness: MultiOfcCases.MultiOfcCaseId
SELECT COUNT(*) AS total_rows, COUNT("MultiOfcCaseId") AS non_null_keys,
       COUNT(DISTINCT "MultiOfcCaseId") AS distinct_keys,
       COUNT("MultiOfcCaseId") - COUNT(DISTINCT "MultiOfcCaseId") AS duplicate_key_excess
FROM "MultiOfcCases";

PROMPT 18. Candidate key uniqueness: PARTYOFFICES.PARTYOFFICEID
SELECT COUNT(*) AS total_rows, COUNT("PARTYOFFICEID") AS non_null_keys,
       COUNT(DISTINCT "PARTYOFFICEID") AS distinct_keys,
       COUNT("PARTYOFFICEID") - COUNT(DISTINCT "PARTYOFFICEID") AS duplicate_key_excess
FROM "PARTYOFFICES";

PROMPT 19. Candidate key uniqueness: PartyOfficeInstructions.InstructionId
SELECT COUNT(*) AS total_rows, COUNT("InstructionId") AS non_null_keys,
       COUNT(DISTINCT "InstructionId") AS distinct_keys,
       COUNT("InstructionId") - COUNT(DISTINCT "InstructionId") AS duplicate_key_excess
FROM "PartyOfficeInstructions";

PROMPT 20. MultiOfcCases to Cases declared-FK coverage
SELECT COUNT(*) AS child_rows,
       COUNT(m."CaseId") AS non_null_parent_refs,
       COUNT(c."CaseId") AS matched_rows,
       SUM(CASE WHEN m."CaseId" IS NOT NULL AND c."CaseId" IS NULL THEN 1 ELSE 0 END) AS unmatched_rows
FROM "MultiOfcCases" m
LEFT JOIN "Cases" c ON c."CaseId" = m."CaseId";

PROMPT 21. MultiOfcCases to OfficeAddress declared-FK coverage
SELECT COUNT(*) AS child_rows,
       COUNT(m."OfficeAddressId") AS non_null_parent_refs,
       COUNT(o."OfficeAddressId") AS matched_rows,
       SUM(CASE WHEN m."OfficeAddressId" IS NOT NULL AND o."OfficeAddressId" IS NULL THEN 1 ELSE 0 END) AS unmatched_rows
FROM "MultiOfcCases" m
LEFT JOIN "OfficeAddress" o ON o."OfficeAddressId" = m."OfficeAddressId";

PROMPT 22. PartyOfficeInstructions to OfficeAddress declared-FK coverage
SELECT COUNT(*) AS child_rows,
       COUNT(p."OfficeAddressId") AS non_null_parent_refs,
       COUNT(o."OfficeAddressId") AS matched_rows,
       SUM(CASE WHEN p."OfficeAddressId" IS NOT NULL AND o."OfficeAddressId" IS NULL THEN 1 ELSE 0 END) AS unmatched_rows
FROM "PartyOfficeInstructions" p
LEFT JOIN "OfficeAddress" o ON o."OfficeAddressId" = p."OfficeAddressId";

PROMPT 23. CounselEngagements row and cancellation profile (counts only)
SELECT COUNT(*) AS engagement_rows,
       COUNT("CaseId") AS non_null_case_refs,
       COUNT("AdvocateId") AS non_null_advocate_refs,
       SUM(CASE WHEN "CaseId" IS NOT NULL AND "AdvocateId" IS NOT NULL THEN 1 ELSE 0 END) AS complete_case_advocate_pairs,
       SUM(CASE WHEN "CancelledOn" IS NULL THEN 1 ELSE 0 END) AS not_cancelled_rows,
       SUM(CASE WHEN "CancelledOn" IS NOT NULL THEN 1 ELSE 0 END) AS cancelled_rows
FROM "CounselEngagements";

PROMPT 24. CounselEngagements reference coverage to Cases and AdvocateInformation
SELECT COUNT(*) AS engagement_rows,
       COUNT(c."CaseId") AS matched_case_refs,
       COUNT(a."AdvocateId") AS matched_advocate_refs,
       SUM(CASE WHEN e."CaseId" IS NOT NULL AND c."CaseId" IS NULL THEN 1 ELSE 0 END) AS unmatched_case_refs,
       SUM(CASE WHEN e."AdvocateId" IS NOT NULL AND a."AdvocateId" IS NULL THEN 1 ELSE 0 END) AS unmatched_advocate_refs
FROM "CounselEngagements" e
LEFT JOIN "Cases" c ON c."CaseId" = e."CaseId"
LEFT JOIN "AdvocateInformation" a ON a."AdvocateId" = e."AdvocateId";

PROMPT 25. Active (not cancelled) engagement reference coverage
SELECT COUNT(*) AS active_engagement_rows,
       COUNT(c."CaseId") AS matched_case_refs,
       COUNT(a."AdvocateId") AS matched_advocate_refs,
       SUM(CASE WHEN e."CaseId" IS NOT NULL AND c."CaseId" IS NULL THEN 1 ELSE 0 END) AS unmatched_case_refs,
       SUM(CASE WHEN e."AdvocateId" IS NOT NULL AND a."AdvocateId" IS NULL THEN 1 ELSE 0 END) AS unmatched_advocate_refs
FROM "CounselEngagements" e
LEFT JOIN "Cases" c ON c."CaseId" = e."CaseId"
LEFT JOIN "AdvocateInformation" a ON a."AdvocateId" = e."AdvocateId"
WHERE e."CancelledOn" IS NULL;

PROMPT 26. Repeated case-advocate engagement pairs (not automatically errors)
SELECT COUNT(*) AS repeated_pair_groups,
       NVL(SUM(pair_count - 1), 0) AS repeated_pair_excess
FROM (
    SELECT COUNT(*) AS pair_count
    FROM "CounselEngagements"
    WHERE "CaseId" IS NOT NULL AND "AdvocateId" IS NOT NULL
    GROUP BY "CaseId", "AdvocateId"
    HAVING COUNT(*) > 1
);

PROMPT 27. Cases with multiple distinct active advocates in CounselEngagements
SELECT COUNT(*) AS cases_with_multiple_active_advocates
FROM (
    SELECT "CaseId"
    FROM "CounselEngagements"
    WHERE "CaseId" IS NOT NULL
      AND "AdvocateId" IS NOT NULL
      AND "CancelledOn" IS NULL
    GROUP BY "CaseId"
    HAVING COUNT(DISTINCT "AdvocateId") > 1
);

PROMPT 28. Compare Cases.AdvocateId with active CounselEngagements allocation
SELECT COUNT(*) AS cases_with_direct_advocate,
       SUM(CASE WHEN EXISTS (
           SELECT 1
           FROM "CounselEngagements" e
           WHERE e."CaseId" = c."CaseId"
             AND e."AdvocateId" = c."AdvocateId"
             AND e."CancelledOn" IS NULL
       ) THEN 1 ELSE 0 END) AS direct_advocate_has_active_engagement,
       SUM(CASE WHEN NOT EXISTS (
           SELECT 1
           FROM "CounselEngagements" e
           WHERE e."CaseId" = c."CaseId"
             AND e."AdvocateId" = c."AdvocateId"
             AND e."CancelledOn" IS NULL
       ) THEN 1 ELSE 0 END) AS direct_advocate_without_active_engagement
FROM "Cases" c
WHERE c."AdvocateId" IS NOT NULL;

