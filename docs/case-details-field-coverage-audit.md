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
