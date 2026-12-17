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
| Case Id | `Cases.CaseId` (internal key) | Identity key; not currently exposed as ordinary display field |
| Plaintiff | `Cases.Plaintiff` | Mapped |
| Defendant | `Cases.Defendant` | Mapped |
| Case Type | `Cases.CaseType` (`category`) | Raw numeric value mapped; lookup label unresolved |
| Case No / Case ID | `Cases.CaseNo` plus internal `CaseId` | Case number mapped; composite display convention not established |
| FIR No | `Cases.FIRNo` | Mapped |
| FIR Date | `Cases.FIRDate` | Mapped |
| Police Station | `Cases.PoliceStation` | Mapped |
| Nature of Case | `Cases.NatureOfCaseId` | Numeric lookup ID mapped; label lookup unresolved |
| Nature of Dispute | `Cases.NatureOfDisputeId` | Numeric lookup ID mapped; label lookup unresolved |
| Advocate Name | Approved `Cases.AdvocateId -> AdvocateInformation.AdvocateId` path | Relationship approved; field selection/result projection needs coverage verification |
| Court Name | Candidate `Cases.CourtId -> Courts.CourtId` | Not approved: live key coverage was insufficient |
| Judge Name | `Cases.JudgeName` | Mapped |
| Case Status | `Cases.CaseStatusId` / `CaseStatus` lookup; separate `Cases.Status` also exists | Semantic distinction and display lookup must be resolved; do not substitute one for the other |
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
| Entered By | No confirmed physical mapping in current case manifest | Unresolved |
| Remarks | `Cases.Remarks` | Mapped |
| Deferred Amt | Candidate `CaseProceeding.DeferredAmount` | Mapped on proceeding entity; case-detail row selection/aggregation semantics not established |
| Recovered Amt | Candidate `CaseProceeding.RecoveredAmount` | Mapped on proceeding entity; case-detail row selection/aggregation semantics not established |
| Circle | Candidate office hierarchy | Lookup/relationship not established |
| Division | Candidate office hierarchy | Lookup/relationship not established |
| Sub Division | `Cases.SubdivisionCode` and/or office hierarchy | Raw code mapping exists; correct label/source not established |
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

**Decision:** key integrity and reference coverage are verified for the three case lookup tables, but user-facing label mappings are not yet enabled. Their actual key/label values and active-status semantics must be inspected first. Courts, Offices, and Circle must not be joined to Cases on the current evidence.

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

The lookup labels and active flags are now known, but a production search mapping still requires confirmation of the CaseType master/source and the correct semantics for NULL CaseTypeId entries. `CaseStatusId=13` is a verified lookup label, but it must not be conflated with the separate Pending Cases report predicate, whose total-count evidence did not match a simple CaseStatusId=13 filter.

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
