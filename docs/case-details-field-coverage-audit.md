# Case Details UI field coverage audit

Status: initial reconciliation of the original LMS Case Details screen against the current reviewed Oracle field manifest. This is an audit artifact, not approval to expose every field.

## Evidence boundary

- Original screen headers were supplied from the user's LMS test session.
- Physical column mappings below are based on the current `app/database/oracle_lms_schema.py` manifest.
- A mapped numeric ID is not equivalent to a user-friendly lookup label.
- A field requiring an unapproved relationship or unresolved business semantics remains unavailable until verified.
- Documents and Actions appear to be UI controls, not ordinary scalar result columns.

## Original screen reconciliation

| Original LMS column | Current mapping / candidate source | Audit status |
|---|---|---|
| Documents | UI document/action control; backing document source not established | UI behavior/source investigation required |
| Actions | UI action control | Exclude from read-only search output |
| Case Id | `Cases.CaseId` (internal key) | Included as the original Case Details display column; keep distinct from Case No / Case ID |
| Plaintiff | `Cases.Plaintiff` | Mapped |
| Defendant | `Cases.Defendant` | Mapped |
| Case Type | `Cases.CaseType` (`category`) | Raw numeric value mapped; lookup label unresolved |
| Case No / Case ID | `Cases.CaseNo` plus internal `CaseId` | Case number mapped; composite display convention not established |
| FIR No | `Cases.FIRNo` | Mapped |
| FIR Date | `Cases.FIRDate` | Mapped |
| Police Station | `Cases.PoliceStation` | Mapped |
| Nature of Case | `Cases.NatureOfCaseId` → `NatureOfCase.NatureOfCaseName` | Verified many-to-one LEFT OUTER lookup; label included |
| Nature of Dispute | `Cases.NatureOfDisputeId` → `NatureOfDispute.NatureOfDisputeName` | Verified many-to-one LEFT OUTER lookup; label included |
| Advocate Name | Approved `Cases.AdvocateId -> AdvocateInformation.AdvocateId` path | Included in the Case Details projection through the approved LEFT OUTER relationship |
| Court Name | Candidate `Cases.CourtId -> Courts.CourtId` | Not approved: live key coverage was insufficient |
| Judge Name | `Cases.JudgeName` | Mapped |
| Case Status | `Cases.CaseStatusId` → `CaseStatus.CaseStatusName` | Direct case-level lookup is verified and is the Case Details/Archived display source; separate numeric `Cases.Status` is not substituted |
| Category | No confirmed physical mapping | Unresolved; do not assume this means CaseStatus |
| Case Title | `Cases.CaseName` | Mapped |
| Institution Date | `Cases.InstitutionDate` | Mapped; source contains abnormal future dates, preserve raw source values |
| Next Hearing | Candidate latest `CaseProceeding.DateOfHearing` for a case | Not parity-approved; report aggregate comparison still differs |
| Disputed Amt | Candidate `CaseProceeding.DisputedAmount` | Mapped on proceeding entity; case-detail row selection/aggregation semantics not established |
| Reference No | `Cases.ReferenceNo` | Mapped |
| File No | `Cases.FileNo` | Mapped |
| Entry No | `Cases.EntryNo` | Mapped |
| Diary No | `Cases.DiaryNo` | Mapped |
| Diary Date | `Cases.DiaryDate` | Mapped |
| Computer No | `Cases.ComputerNo` | Mapped |
| Computer Date | `Cases.ComputerDate` | Mapped |
| Printing Date | `Cases.PrintingDate` | Mapped |
| Entered By | `Cases.AddedBy` → `Users.UserId` / `Users.UserName` | Verified LEFT OUTER lookup; one unmatched case remains NULL |
| Remarks | `Cases.Remarks` | Mapped |
| Deferred Amt | Candidate `CaseProceeding.DeferredAmount` | Mapped on proceeding entity; case-detail row selection/aggregation semantics not established |
| Recovered Amt | Candidate `CaseProceeding.RecoveredAmount` | Mapped on proceeding entity; case-detail row selection/aggregation semantics not established |
| Circle | `Cases.SubdivisionCode` → `TBL_SUBDIV_HIERARCHY.SUBDIV_CODE` | Verified approved hierarchy relationship; label included |
| Division | `Cases.SubdivisionCode` → `TBL_SUBDIV_HIERARCHY.SUBDIV_CODE` | Verified approved hierarchy relationship; label included |
| Sub Division | `Cases.SubdivisionCode` → `TBL_SUBDIV_HIERARCHY.SUBDIV_CODE` | Verified approved hierarchy relationship; subdivision label included |
| Party Office | Candidate `Cases.PartyOfficeId` | Numeric ID mapped; lookup label/source not established |

## Live Oracle lookup-integrity evidence (2026-12-16)

The user ran `scripts.validate_oracle_case_detail_lookups` against the read-only LMS test schema. The validator returned aggregate counts only:

| Lookup / candidate | Lookup rows | Key quality | Case reference coverage |
|---|---:|---|---|
| `CaseStatus` | 18 | 18 non-null, 18 distinct, 0 duplicate groups | `Cases.CaseStatusId`: 51,066 non-null; 51,066 matched |
| `NatureOfCase` | 29 | 29 non-null, 29 distinct, 0 duplicate groups | `Cases.NatureOfCaseId`: 51,066 non-null; 51,066 matched |
| `NatureOfDispute` | 45 | 45 non-null, 45 distinct, 0 duplicate groups | `Cases.NatureOfDisputeId`: 51,066 non-null; 51,066 matched |
| `Courts` | 5 | 5 non-null, 5 distinct, 0 duplicate groups | `Cases.CourtId`: 51,066 non-null; only 108 matched |
| `Offices` | 5 | 5 non-null, 5 distinct, 0 duplicate groups | `Cases.OfficeId` and `Cases.PartyOfficeId`: zero non-null values |
| `Circle` | 9 | 9 non-null, 9 distinct, 0 duplicate groups | No case-to-circle relationship validated |

Additional classification evidence: `NatureOfCase` contains 2 distinct non-null `CaseTypeId` values; `NatureOfDispute` contains 1. This does not establish that either column maps to `Cases.CaseType`; that mapping remains unresolved.

**Decision:** NatureOfCase, NatureOfDispute, and CaseStatus key integrity and user-facing labels are verified and enabled through direct approved lookup relationships. CaseType remains unresolved. Courts, Offices, and Party Office must not be joined to Cases on the current evidence.

The next read-only inspection is implemented in `scripts/inspect_oracle_case_detail_lookup_values.py`. It reads only the 18, 29, and 45 lookup rows, including labels, status flags, and CaseTypeId classifications; it does not query case records or enable mappings.

## Immediate engineering conclusions

1. The case manifest already contains many fields that were not in the narrow default result projection. Default search output and complete-detail output must be audited separately.
2. Add lookup metadata only after identifying the exact lookup table, key, label column, and live key coverage. Do not translate values from guessed numeric codes.
3. Do not enable the Courts join on the current evidence.
4. Do not claim Next Hearing parity until the LMS report's row-selection rule is known. Current latest-hearing aggregate candidates are close but not exact.
5. CaseProceeding is one-to-many. Case-detail amounts and Next Hearing require an explicit row-selection/aggregation rule; joining all proceedings into a single case row would duplicate cases.
6. The approved Case-Advocate relationship can support Advocate Name, but its inclusion in the Case Details projection needs a regression test.
7. Continue the same field-by-field reconciliation for Advocate, Proceedings, Direction Cases, Court Clerk, Offices, and reports before declaring module coverage complete.

## Acceptance criteria

- Every original screen header is classified as mapped, lookup-backed, relationship-backed, UI-only, or unresolved.
- Every lookup label is backed by a verified key-to-label source and data-quality check.
- One-to-many values have an explicit latest/current/aggregate rule, with duplicate and tie behavior documented.
- Search result columns, pagination, and CSV/TSV exports preserve the same reviewed field set.
- Automated tests cover the approved mappings and reject unresolved joins/lookups.


## Live lookup-label inspection (2026-12-16)

The user ran `scripts.inspect_oracle_case_detail_lookup_values.py` against the read-only LMS test schema. The output confirms:

- `CaseStatus`: 18 rows, all `Status=1`; `CaseStatusId=13` is labelled `Pending`.
- `NatureOfCase`: 29 rows; 28 active and one inactive (`Test`, ID 15). Non-NULL `CaseTypeId` values are 3 and 10; 17 entries have NULL `CaseTypeId`.
- `NatureOfDispute`: 45 rows, all active. Its non-NULL `CaseTypeId` is 3; 14 entries have NULL `CaseTypeId`.
- Neither lookup's `CaseTypeId` classification has yet been proven to correspond to `Cases.CaseType`. Do not translate Civil or other CaseType labels to numeric values using these IDs.

The lookup labels and active flags are now known, but a production search mapping still requires confirmation of the CaseType master/source and the correct semantics for NULL CaseTypeId entries. `CaseStatusId=13` is the verified lookup label "Pending", but the Pending Cases report uses the separately count-reconciled predicate `Cases.CaseStatusId NOT IN (10, 11)` (LMS total 34,375), not a simple `CaseStatusId=13` filter.

A new metadata-only discovery script, `scripts/discover_oracle_case_type_lookup.py`, searches `ALL_TAB_COLUMNS` for tables and columns whose names indicate CaseType/category metadata. It does not query business rows or enable a mapping. Its output is the next evidence needed to identify the correct master table and label column.


## Verified lookup integration (2026-12-17)

The read-only lookup validation and label inspection have now been carried
through into the Oracle Smart Search manifest:

| Case field | Lookup table | Key / label | Live evidence |
|---|---|---|---|
| `Cases.CaseStatusId` | `CaseStatus` | `CaseStatusId` / `CaseStatusName` | 18 lookup rows; unique non-null key; all 51,066 case references matched |
| `Cases.NatureOfCaseId` | `NatureOfCase` | `NatureOfCaseId` / `NatureOfCaseName` | 29 lookup rows; unique non-null key; all 51,066 case references matched |
| `Cases.NatureOfDisputeId` | `NatureOfDispute` | `NatureOfDisputeId` / `NatureOfDisputeName` | 45 lookup rows; unique non-null key; all 51,066 case references matched |

All three are explicit many-to-one LEFT OUTER JOINs. The join preserves the
case row if a future record has no lookup match. Every physical field in these
three lookup tables is mapped as displayable and filterable, including status
and the independent `CaseTypeId` classification fields.

The label inspection found 18 active CaseStatus rows, 28 active and one
inactive NatureOfCase row, and 45 active NatureOfDispute rows. The inactive
NatureOfCase value is retained rather than silently discarded, so historical
case references can still resolve.

This does **not** establish a relationship between either lookup's
`CaseTypeId` and `Cases.CaseType`. No Civil/Criminal translation or
CaseType label is inferred. The separate CaseType master/source remains an
open item.

## Smart Search projection alignment — 2026-12-24

The Oracle Case Details and Archived Cases requests now share a dedicated
screen projection instead of using the generic all-displayable-registry-fields
expansion. It selects the
35 non-UI display-column slots in the original grid order:

1. Case Id
2. Plaintiff
3. Defendant
4. Case Type
5. Case No / Case ID
6. FIR No
7. FIR Date
8. Police Station
9. Nature of Case
10. Nature of Dispute
11. Advocate Name
12. Court Name
13. Judge Name
14. Case Status
15. Category
16. Case Title
17. Institution Date
18. Next Hearing
19. Disputed Amt
20. Reference No
21. File No
22. Entry No
23. Diary No
24. Diary Date
25. Computer No
26. Computer Date
27. Printing Date
28. Entered By
29. Remarks
30. Deferred Amt
31. Recovered Amt
32. Circle
33. Division
34. Sub Division
35. Party Office

The original grid's row number is presentation-generated. Documents and Actions
are controls rather than scalar fields; they are not fabricated as database
values. Document rendering still requires a separately validated case-document
relationship and safe View behavior. Actions remain unavailable in this
read-only search application.

Verified lookup labels are selected for Nature of Case, Nature of Dispute,
and Case Status (direct Cases.CaseStatusId → CaseStatus lookup). Category is
retained as a separate empty display slot because the UI-to-Oracle audit has
not established its source or label semantics; it must not duplicate
CaseStatus or expose a numeric code. Advocate Name, Entered By, and subdivision hierarchy use the
existing approved LEFT OUTER relationships. Latest proceeding values are
currently selected by descending CaseProceedingId; parity with the LMS
Next Hearing and amount rules is not yet proven.

**Still unresolved and deliberately not translated from numeric IDs:**

- Case Type: Cases.CaseType is numeric, but its exact Civil/Criminal lookup
  master and key/label relationship have not been verified. The screen
  projection must not display raw values such as 11 as if they were labels.
- Court Name: the Cases-to-Courts key match was inadequate; output remains
  NULL rather than an unverified court label.
- Party Office: Cases PartyOfficeId references were not populated in the
  recorded live validation; no case-to-party-office relationship is approved.
- Documents: the exact case/document join and document-selection behavior have
  not passed relationship validation.

The captured Case Details and Archived Cases grids have 38 headers: 35 non-UI display slots above plus
the UI row ordinal, Documents control, and Actions control. The 35-slot
projection is therefore not a claim that all 38 headers are implemented.

## LMS-wide module alignment status

The authenticated inventory contains 35 unique LMS routes, 500 result-column
labels, 279 form labels, 94 select controls, and 182 input controls. The
current repository audit explicitly marks several report predicates,
relationships, filters, and output derivations unresolved. The module suite
must not be described as fully aligned until every route has a per-screen
column/filter mapping, approved Oracle source, and representative row-level
parity evidence. In particular, the existing reports-first reconciliation
documents known gaps in Pending, Unattended, Initiated, Decided, Civil &
Criminal by Reference, and other report families.