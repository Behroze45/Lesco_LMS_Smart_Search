# LMS UI-to-entity scope audit

Branch reviewed: `party-office-field-integration`

Evidence reviewed:
- `docs/lms-ui-inventory-audit.md`: authenticated user-supplied capture, 37 page visits, 35 unique LMS routes.
- `app/database/oracle_lms_schema.py`: 26 explicit Oracle entity mappings and approved relationship declarations.
- `docs/lms-schema-discovery-matrix.md`: module/report source candidates and outstanding evidence gates.

## Important counting rule

The 26 entries in `ORACLE_ENTITIES` are database entities, not 26 LMS modules. Some entities represent visible screens; others are supporting data sources for a visible screen. A table's presence in Oracle alone is not sufficient reason to expose it as an independent Smart Search entity.

This audit does not infer an unrecorded UI relationship from similar names. It also does not remove an existing mapping solely because a screen capture omitted a field; the capture may not include hidden tabs, modals, or role-specific controls.

## Entity-by-entity reconciliation

| Current logical entity | Physical Oracle object | UI evidence in captured inventory | Scope assessment |
|---|---|---|---|
| `case` | `Cases` | Case Details, Archived Cases, Cases up to 1 Lac, Pending/Unattended/Initiated/Decided and other case reports | Direct UI-backed |
| `advocate` | `AdvocateInformation` | Add Advocate, Advocate Details, advocate filters and report columns | Direct UI-backed |
| `case_proceeding` | `CaseProceeding` | Daily Diary, case hearing/proceeding details and case report columns | Direct UI-backed |
| `direction_case` | `DirectionCases` | Direction Cases | Direct UI-backed |
| `advocate_payment` | `AdvocatePayments` | Fee Bills, Advocate Fees & Advances, Monthly Payments Due; source is empty in validated test DB | UI-backed source candidate; report calculations/parity remain open |
| `counsel_engagement` | `CounselEngagements` | Counsel-wise report has a Counsel filter; no captured output headers; source was empty in validated test DB | UI-related candidate, not a confirmed independent screen |
| `direction_case_action` | `DirectionCaseActions` | Clerk Compliance filters suggest compliance/action workflow; no result headers captured; source is empty in validated test DB | Supporting candidate; exact UI-to-column semantics remain open |
| `court_clerk` | `TBL_CourtClerk` | Court Clerk Info, Clerk Compliance, Court Clerk Report | Direct UI-backed |
| `court_clerk_designation` | `TBL_CourtClerkDesignation` | Designation filter on Court Clerk Info and Clerk Compliance | Supporting UI-backed lookup |
| `office` | `Offices` | Office-wise Tracking; office-related filters in multiple screens | Direct/report-backed; exact hierarchy semantics remain open |
| `office_address` | `OfficeAddress` | Office geography filters and office-level workflows | Supporting candidate; exact field parity remains open |
| `court` | `Courts` | Add Court; Court filter in Daily Diary and case screens | Direct UI-backed lookup; Cases-to-Courts join remains rejected |
| `decision` | `Decisions` | Decided Cases report | UI-backed source candidate; report logic and CaseId relationship remain unverified |
| `case_approval` | `CaseApproval` | Fee Bills has a “Fee Bill Approved” filter, but the capture does not prove this table is its source | Unverified mapping-to-screen; do not treat as a confirmed LMS module |
| `case_status` | `CaseStatus` | Case Details and report Case Status filters | Supporting UI-backed lookup |
| `nature_of_case` | `NatureOfCase` | Case Details Nature of Case filter | Supporting UI-backed lookup |
| `nature_of_dispute` | `NatureOfDispute` | Case Details Nature of Dispute filter | Supporting UI-backed lookup |
| `party_office` | `PARTYOFFICES` | Party Offices screen; Party Office filters elsewhere | Direct UI-backed |
| `party_office_instruction` | `PartyOfficeInstructions` | Party Offices screen exposes Instructions | Supporting UI-backed; exact output/field semantics remain open |
| `multi_office_case` | `MultiOfcCases` | Office-wise and case office-related UI concepts are visible, but no captured screen explicitly names this table/workflow | Candidate only; UI linkage requires confirmation |
| `case_attachment` | `CaseAttachments` | No distinct attachment screen/result is established by the captured route inventory | Unverified from current UI capture |
| `document` | `Documents` | Add Advocate exposes a PDF document control; this does not prove this table is its source | Unverified source mapping |
| `document_record` | `DOCUMENTS` | No distinct document-management screen is established by the captured route inventory | Unverified from current UI capture |
| `legacy_document` | `DOCUMENTSOLD` | No distinct legacy-document screen is established by the captured route inventory | Unverified from current UI capture |
| `tariff` | `TBL_MD_TARIFFS` | No captured screen explicitly identifies a tariff master; fee-related reports are not enough to prove the source | Unverified source mapping |
| `area_of_practice` | `AreaOfPractice` | No captured field label in the summarized Add Advocate controls explicitly identifies Area of Practice | Unverified from current UI capture |

## Findings and corrective scope

1. **No 26-entity-to-26-module claim is valid.** The registry contains a mixture of direct UI entities, supporting lookups, report-source candidates and unverified candidates.
2. **Clearly UI-backed mappings** include Cases, AdvocateInformation, CaseProceeding, DirectionCases, Court Clerk, Party Offices, Courts and the Case Details lookups.
3. **Supporting mappings** such as designation, case status, nature lookups and Party Office instructions must remain supporting entities; they are not separate menu modules.
4. **Do not promote unverified candidates to standalone Smart Search modules.** Current capture does not establish UI source parity for CaseApproval, CaseAttachments, Documents/DOCUMENTS/DOCUMENTSOLD, tariff, AreaOfPractice, or MultiOfcCases. CounselEngagements and DirectionCaseActions have related report/workflow evidence but remain candidates pending field-level confirmation.
5. **No existing entity is deleted by this audit.** The evidence currently available is a route/label inventory, not the complete underlying UI JSON with every nested control, modal, tab, and field-to-source binding. Removing a mapping now could incorrectly discard a supporting source. The unverified entities must be excluded from any claim of completed UI scope until reconciled.
6. **No joins are inferred from this audit.** The current registry separately records 19 evidence-backed direct relationships. Only those explicit edges may be traversed: LEFT OUTER joins preserve their declared left side; INNER joins can be traversed in either direction. Unlisted multi-hop paths, including CaseApproval-to-Case, Decision-to-Case, and Documents-to-Case, remain blocked. MultiOfcCases-to-OfficeAddress is an explicitly reviewed direct edge, not an inferred join.
7. **All mapped physical fields remain subject to field-coverage verification.** A field must not be omitted merely because it is audit metadata or the source table currently has zero rows. Where a source is confirmed as UI-backed, expose all of its original UI fields supported by the schema and record any technical restriction explicitly.

## 2026-12-24 integrated projection audit

Deterministic data-column projections are now defined for these captured grids:

| LMS screen | Scalar data columns | UI-only columns excluded |
|---|---:|---|
| Case Details | 35 | #, Documents, Actions |
| Archived Cases | 35 | #, Documents, Actions |
| Cases by Reference | 41 | #, Action |
| Pending Cases | 15 | # |
| Unattended Cases | 34 | S.NO |
| Initiated Cases | 18 | # |
| Decided Cases | 31 | #, Action |
| Cases up to 1 Lac detail grid (/upto-1lac-cases) | 35 | #, Documents, Actions |
| Reconcile Cases | 13 | row/action controls |
| Daily Diary | 10 | SR NO, ACTION |
| Court Clerk Report | 6 | SR NO |
| Advocate Efficiency Report | 15 | SR NO |

The projection count is not proof of full report parity. The detailed route currently applies a candidate latest-proceeding disputed-amount range (0–100,000); the original report SQL/source must be checked before treating that predicate as verified. The separate /upto-1lac summary route has three result tables (status totals, circle/division totals, and a detail list); those aggregate tables are not yet implemented because their aggregation source/formulas have not been verified. Unverified labels are retained as NULL display placeholders rather than exposing numeric IDs or inventing joins. Current placeholders include Case Type, Court, Office, Party Office, Counsel Engaged, Decided Date, Daily Diary Next Date, Court Clerk User/Office details, and Advocate Efficiency Station/aggregate metrics. The Advocate Efficiency totals and percentages still need a verified aggregate source.

The Case Details/Archived Case Status column uses the direct `Cases.CaseStatusId → CaseStatus` lookup. Pending Cases uses the count-reconciled predicate `Cases.CaseStatusId NOT IN (10, 11)` (LMS total 34,375), not a simple `Pending` label filter. A regression test now constructs the Case Details join tree including `TBL_SUBDIV_HIERARCHY`; it must be run locally before claiming runtime success.

## Remaining work order

1. Reconcile the full field-to-source binding and filters for Direction Cases and Party Offices against the complete UI JSON.
2. Add explicit projections for remaining captured reports: Color Wise, Office-wise, Stay Orders, Recovery, Theft Ageing, Theft Convictions & Recovery, Advocate Fees & Advances, Monthly Payments Due, Status-wise and Assistant Performance.
3. Verify business predicates, date boundaries, latest-hearing selection, aggregate formulas and result ordering for every existing projection; column parity alone is insufficient.
4. Resolve the unverified candidate mappings above against the original UI JSON's full controls/columns before treating them as in-scope.
5. Keep Add Case explicitly marked as a capture gap: the supplied capture contains the route but no form labels, inputs, selects or result headers.

## Completion statement

This is a scope reconciliation audit, not a declaration that all LMS reports are implemented. The captured UI inventory covers the visible routes, while full field-to-source parity and report behavior remain incomplete. Continue implementation only from the captured LMS screens and their verified supporting sources.
