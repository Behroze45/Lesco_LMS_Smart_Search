# Phase 3 — Case Management End-to-End Acceptance Plan

## Objective

Deliver a reliable, read-only Case Management search capability against the LMS Oracle test schema. Preserve existing LMS login authorization and manual workflows. Natural-language search is additive; it does not replace existing reports or screens.

## Current verified foundation

- Oracle `Cases` entity maps to physical table `Cases`, with declared primary key `CaseId`.
- Case fields are exposed only through the reviewed Oracle schema registry.
- `Cases.AdvocateId → AdvocateInformation.AdvocateId` is approved as a many-to-one LEFT OUTER relationship. Live integrity validation found 693 unmatched non-null case references, so unmatched cases must remain visible with NULL advocate fields.
- `Cases.CaseId → CaseProceeding.CaseId` is approved as a one-to-many INNER relationship. Live validation found all proceeding references matched. Adapter returns parent and child result tables separately, paginates parents before child retrieval, and enforces a 5,000-child-row safety limit.
- Oracle execution is read-only, bound-parameter based, bounded, and protected by a configurable per-round-trip timeout.
- Automated baseline at Phase 3 start: 184 tests and 12 subtests passed; Ruff clean. Oracle timeout smoke test passed.

## Pending Cases report — UI specification captured

The user supplied the existing LMS Pending Cases report filter labels and output headings. This is UI evidence, not proof of the underlying SQL predicate.

Filters shown:
- Institution Date From / Institution Date To
- Entry Date From / Entry Date To
- Next Hearing From / Next Hearing To
- Advocate

Output columns shown:
- Case No / Case ID
- FIR No
- FIR Date
- Police Station
- Case Title
- Plaintiff
- Defendant
- Advocate

Aggregate investigation update:
- The LMS Pending Cases report displayed 34,375 records with all report filters blank.
- Oracle aggregate verification found 51,066 total Cases, 34,375 rows where `CaseStatusId NOT IN (10, 11)`, 16,691 rows where `CaseStatusId IN (10, 11)`, and zero NULL case statuses. The counts reconcile exactly.
- This is strong evidence for a candidate report predicate that excludes Decision Against (10) and Decision In Favour (11), but it is not proof of the original application SQL. Do not mark the predicate as source-confirmed until the report logic or further parity checks establish it.
- Date metadata confirms `Cases.InstitutionDate`, `Cases.AddedDatetime`, and `CaseProceeding.DateOfHearing` exist as DATE columns.
- Verified date-column aggregates: `Cases.InstitutionDate` has 51,065 populated values (min 2009-03-20; max 5025-07-30); `Cases.AddedDatetime` has 51,066 populated values (2025-09-25 through 2026-12-11); `CaseProceeding.DateOfHearing` has 149,481 populated values and 6,495 NULLs (min 2006-10-02; max 3026-10-05). Outlier future years exist in InstitutionDate and DateOfHearing; stored data must not be silently rewritten or normalized.
- Year-grouping diagnostics returned 149,480 hearing-date rows while a direct aggregate and year-extraction completeness check both returned 149,481 populated/year-assigned rows. Treat the one-row discrepancy as an unresolved diagnostic/output reconciliation issue, not a missing date.
- UI date-filter parity tests were run with each filter independently set to 2025-01-01 through 2025-12-31 and all other date filters blank. Results: Institution Date = 12,643; Entry Date = 13,940; Next Hearing = 3,816.
- Combined UI tests: Institution Date + Entry Date for the same 2025 range = 8,307; all three date filters for the same range = 1,999. The progressively smaller results are consistent with the filters combining as AND predicates, but do not reveal the exact source SQL or duplicate-handling implementation.
- Follow-up read-only Oracle parity diagnostic used the same half-open date range `[2025-01-01, 2026-01-01)` and the candidate baseline `Cases.CaseStatusId NOT IN (10, 11)`. Its aggregate counts matched the LMS exactly for Institution Date (12,643), Entry Date candidate `Cases.AddedDatetime` (13,940), and Institution + Entry (8,307). This materially strengthens the `AddedDatetime` mapping hypothesis, but count parity alone does not source-confirm it.
- For Next Hearing, the diagnostic found 12,327 distinct candidate-baseline cases with any linked proceeding date in range, versus 3,910 with the latest dated proceeding in range; the LMS report returned 3,816. With all three date filters, the diagnostic returned 7,048 using any hearing date and 2,028 using the latest dated proceeding, versus 1,999 in the LMS. Latest-date logic is therefore substantially closer but remains off by 94 cases for Next Hearing alone and 29 for all three filters. Do not implement it as exact report parity yet.
- Latest-date diagnostics also found 58,837 proceeding rows at each case's maximum hearing date across 49,818 cases with at least one dated proceeding (9,019 additional rows from same-date ties). The date-filter parity counts are distinct-case counts; the tie diagnostic reinforces the need to define duplicate/tie handling before reproducing report row semantics.
- Same-day Institution Date test (From = To = 2025-01-01; other date filters blank) displayed “Showing 10 pending cases”. The supplied UI text did not include a total-record count for this test, so record 10 as the displayed row count only. This demonstrates that the same-day range is accepted and returns results; it is not sufficient by itself to prove the precise timestamp boundary implementation.
- The report displays 20 records per page in the supplied examples. Observed page counts: baseline 1,719 pages; Institution Date 2025 = 633; Entry Date 2025 = 697; Next Hearing 2025 = 191; Institution + Entry = 416; all three = 100. Page counts are consistent with the supplied totals and 20-row pagination.

Still unresolved:
- Exact physical source column and mapping for Entry Date. `Cases.AddedDatetime` is a candidate only, not yet source-confirmed.
- Whether Next Hearing uses `CaseProceeding.DateOfHearing`, latest dated proceeding, any dated proceeding, or report-specific logic.
- Whether the report's Pending predicate uses `Cases.Status`, `Cases.CaseStatusId`, `CaseProceeding.CaseStatusId`, another source, or a combination.
- Exact inclusive/exclusive timestamp boundary handling, ordering, and duplicate suppression.
- Exact SQL/source logic and representative row-level parity. Aggregate count matches are useful evidence but cannot prove the report predicate or source-field mapping.

A read-only inspection utility, `scripts/inspect_oracle_pending_case_metadata.py`, reports date/timestamp column metadata for `Cases` and `CaseProceeding`, and grouped status-value counts for `Cases.Status`, `Cases.CaseStatusId`, `CaseProceeding.CaseStatusId`, `CaseProceeding.HearingDateStatus`, and available `CaseStatus` columns. It deliberately omits case identifiers and business-row values. Its output is descriptive evidence only; it must not be used to infer the Pending report predicate.

## Delivery sequence

### 3.1 Case Search and Case Details

- Verify the existing logical field names, physical Oracle columns, data types, display/filter/sort permissions, and null behavior for every exposed Case field.
- Verify natural-language search plans for case number, title, file number, diary number, reference number, plaintiff/defendant, case category/type, dates, and other already-approved Case fields.
- Verify AND filters, OR filters, date comparisons, numeric comparisons, null checks, sorting, pagination, and deterministic tie-breaking.
- Confirm that full-detail requests expose only fields marked displayable by the registry.
- Confirm that no internal key or restricted field is accidentally displayed.

Acceptance:
- Each tested field resolves to the intended physical column.
- Invalid fields/operators and unauthorized fields fail closed.
- Pagination has no duplicate or skipped parent records across adjacent pages on a stable fixture.
- All query values are bound parameters; no user value is interpolated into SQL.
- Result counts and representative rows match the authorized LMS test examples.

### 3.2 Case + Advocate

- Exercise the approved LEFT OUTER join through the public search service and Oracle data-access adapter.
- Verify case records with matched advocates and cases with unmatched advocate references.
- Verify filters and sorting on both Case and Advocate fields.
- Preserve one output row per case for this many-to-one relationship.

Acceptance:
- Unmatched cases remain in the result with NULL advocate values.
- Join result does not multiply case rows.
- Cross-entity AND/OR conditions and sorting match the documented planner semantics.

### 3.3 Case + Proceedings

- Exercise the approved one-to-many relationship through the public search service.
- Verify parent-key pagination, separate parent/child result tables, child filters, parent qualification through child filters, and child sorting.
- Verify INNER semantics and bounded child retrieval.

Acceptance:
- Parent pagination is applied before child retrieval.
- Parent and child rows are linked by the returned parent key.
- More than 5,000 child rows fails closed with an explicit limit error; no silent partial result is returned.
- Unsupported multi-hop and mixed parent/child OR shapes remain rejected.

### 3.4 Existing report parity

For each report, capture the existing LMS report's filter definitions, status mappings, date boundaries, output columns, ordering, and representative aggregate totals before implementing a search equivalent:

- Pending Cases
- Unattended Cases
- Stay Orders > 6 Months
- Newly Initiated
- Colored Case
- Decided Cases
- Civil & Criminal by Reference
- Reconcile Cases

Do not infer status meanings from numeric codes or column names. Obtain the report's existing SQL/business logic or compare authorized test examples with the LMS output. Record any report whose exact predicate/source remains unknown as blocked rather than guessing.

### 3.5 Regression and release gate

- Add deterministic fixtures for each accepted business rule and report predicate.
- Run the complete test suite and Ruff.
- Run read-only Oracle smoke checks using non-sensitive aggregate or representative test examples approved for this purpose.
- Compare Smart Search results with the corresponding LMS screen/report on the same test dataset.
- Confirm query limits, timeout, read-only transaction guard, and sensitive-field exclusions.

## Explicit exclusions for this phase

- No writes, updates, deletes, or LMS workflow actions.
- No unverified Court lookup join; `Cases.CourtId` is not approved for joining to `Courts`.
- No new relationship approval based only on matching column names.
- No customer/billing/CIBS integration.
- No invented Pending/Decided status codes or report predicates.
- No production-wide performance claim based only on the test database.

## Phase completion criteria

Phase 3 is complete only when Case Search/Details, approved Advocate and Proceedings joins, report predicates, and representative output parity have passed the acceptance gates above. A green unit-test suite alone is not sufficient.
