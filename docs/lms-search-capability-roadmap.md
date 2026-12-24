# LMS Smart Search — Functional Capability Roadmap

## Phase tracking

- Phase 1 — Business schema discovery: **complete (metadata/catalog scope)**. The read-only refresh inspected 112 Oracle tables across 33 module/report profiles; 59 tables matched at least one profile and 53 had no high-signal match. See [LMS schema discovery matrix](lms-schema-discovery-matrix.md). Report business-rule parity and unresolved source confirmation remain later delivery gates.
- Phase 2 — Search planner and relationship architecture: **implementation present; latest regression suite must be rerun after this audit update**. The current registry contains 19 evidence-backed direct relationships. LEFT OUTER joins preserve the declared left entity; INNER joins are executable in either direction; unlisted multi-hop paths remain blocked. The user's last local baseline before this update was 329 passed and 18 subtests passed, with Ruff clean; that result does not cover the current unpulled changes.
- Phase 3 — Case Management end-to-end: **core search and captured report projections are implemented; business-rule parity remains open**. Pending Cases status predicate is count-reconciled as `Cases.CaseStatusId NOT IN (10, 11)` (LMS total 34,375). Institution/Entry/Next Hearing date-filter basis and boundaries, latest-hearing selection, and ordering still require validation. The separate /upto-1lac summary route's three aggregate tables are not implemented pending verified aggregate sources/formulas; its detail route uses the 35-column Case Details grid. Do not restart completed Case Search/join work; close only the outstanding report-specific evidence gates.
- Phase 4 — Advocate, Proceedings, Direction Cases, and court operations: **mappings and direct relationships exist; screen/report acceptance remains incomplete**. AdvocatePayments, DirectionCases, DirectionCaseActions, PartyOfficeInstructions and MultiOfcCases have reviewed direct relationships in the registry. Advocate Efficiency now preserves its captured columns, but Station and aggregate metrics remain NULL until their source logic is verified. Next work is to verify full field exposure, filters and report behavior; do not infer additional joins.
- Phases 5–7 — Remaining court-clerk/office, customer/billing/CIBS, and report integration work: not complete.

## Purpose
Prioritize Smart Search by actual LESCO LMS modules and reports. Oracle tables are implementation details, not the product backlog. A table is added only when it supports a named workflow/report and its fields, sensitivity, keys, and required relationships have been reviewed.

This roadmap does not approve relationships by itself. The Oracle adapter executes cross-entity queries only through explicitly approved registry paths. The current 19 direct approved edges are recorded in `ORACLE_RELATIONSHIPS`: `case_advocate`, `case_proceedings`, `court_clerk_designation`, `case_status_lookup`, `proceeding_case_status_lookup`, `case_entered_by_user`, `case_subdivision_hierarchy`, `case_nature_of_case_lookup`, `case_nature_of_dispute_lookup`, `direction_case_court`, `direction_case_office`, `direction_case_source_case`, `direction_case_action_parent`, `direction_case_action_office`, `advocate_payment_advocate`, `advocate_payment_case`, `party_office_instruction_address`, `multi_office_case_case`, and `multi_office_case_address`. Each edge carries its evidence and join semantics. Direct one-to-many execution uses parent-key pagination and bounded child retrieval; unlisted multi-hop/fan-out paths remain blocked.

## Product rules
1. Preserve existing LMS login/authorization and ordinary manual filters/reports.
2. Accept natural-language English, Roman Urdu, and Urdu; users must not need Oracle names.
3. Support combinations of approved fields/conditions. Customer Profile identifiers are for identity resolution, not a whitelist of searchable fields.
4. Clarify only genuine ambiguity and retain constraints across turns.
5. Never infer joins from similar column names. Validate cardinality, nulls, unmatched rows, and duplicates.
6. Keep CNIC, NTN, contact details, addresses, credentials, tokens, document paths, and unapproved customer/billing fields out of LLM context and results.
7. Keep Oracle read-only and bounded. No unbounded scans of large AMS/CIBS tables.

## Functional scope and priority

### P0 — Legal case search and case management
Modules/reports: Case Management / Case Details; Pending Cases; Unattended Cases; Stay Orders > 6 Months; Civil & Criminal by Reference; Newly Initiated; Colored Case; Decided Cases; Reconcile Cases.

Expected behavior: search approved case number/title/file/diary/reference/type/status/date/stay fields; combine AND/OR conditions; support date ranges, numeric comparisons, null checks, sorting, and bounded limits. Interpret report language as business intent rather than hard-coded report names. Do not fabricate joined columns.

Readiness: Cases mapping and live metadata validation exist. Exact report definitions (pending, unattended, colored, decided, etc.) must be compared with current LMS behavior. Court and reference lookup joins are not enabled merely because IDs exist on Cases.

### P1 — Advocate and legal-work tracking
Modules/reports: Advocate Panel / Advocate Details; Daily Diary; Fee Bill; Advocate Efficiency; Counsel-wise; Advocate Fees & Advances; Monthly Payments Due.

Expected behavior: search approved advocate, proceeding, and payment fields independently; support confirmed date/status/fee/payment conditions; combined case/advocate/proceeding results only after the report's relationship is approved; preserve unmatched records where required.

Readiness: AdvocateInformation, CaseProceeding, and AdvocatePayments mappings exist. Cases-to-AdvocateInformation and Cases-to-CaseProceeding are live-approved in the executable registry; direct one-to-many retrieval uses parent-key pagination and bounded separate child results. CounselEngagements is not a usable allocation mapping based on current investigation. Report formulas still need parity checks.

### P1 — Direction cases, compliance, and office tracking
Modules/reports: Direction Cases; Clerk Compliance; Office-wise Tracking; Assistant Work Report.

Expected behavior: search file/WP numbers, received/order/deadline/compliance dates, status, action type, and approved office fields. Actions can be returned as a separate result set. Join direction cases, actions, clerks, or offices only after precise relationship/cardinality validation. Do not expose actor IDs or unrestricted instruction text.

Readiness: DirectionCases, DirectionCaseActions, Offices, OfficeAddress, Court Clerk, PartyOfficeInstructions and MultiOfcCases have mapped entities and reviewed direct relationship edges where listed in `ORACLE_RELATIONSHIPS`. This does not establish complete UI field coverage or report parity; unresolved screen columns remain placeholders until source and semantics are verified.

### P2 — Court and court-clerk operations
Modules/reports: Court Clerk; Court Clerk Info; Court Clerk Report; Add Court (read-only information only); Court lookup.

Expected behavior: search approved clerk name, subdivision, designation, and court lookup fields. Clerk mobile is included because it is an original report column; raw user references remain hidden. The user-name and office-name/code report columns are retained as NULL placeholders until their exact lookup sources are verified. No Add/Update action is permitted.

Readiness: Court Clerk, Court Clerk Designation, and Courts mappings exist. Clerk/designation join is live-approved as a many-to-one LEFT OUTER JOIN. Clerk and designation keys are live-validated unique, although Oracle declares no primary keys on those columns. Cases.CourtId does not reliably match Courts.CourtId; do not join until the true court identifier source is resolved.

### P3 — Customer profile and billing/report suite (separate approval gate)
Modules/reports: Search Consumer / Customer Profile; Billing Parameters; Meter Reading; Billing Details; Bill Adjustment Details; Payment Details; Customer Data Summary; Reference Number History; Deferments (CIBS).

Customer identity-resolution inputs: Reference No, CNIC No, Customer ID, Old Reference No, NTN No, Meter Number. These locate the customer only; after resolution, a query may target any separately approved field in the eight profile modules.

Required controls: data-owner/privacy approval; mask sensitive identifiers before LLM calls and route exact identifier matching in Python; verify source-of-truth and customer joins; establish selective/indexed lookup paths before multi-million-row billing/CIBS queries; preserve existing individual reports as well as any additive combined profile.

Readiness: sources have been discovered but are not generally approved in the Oracle search allowlist. Large AMS/CIBS tables require bounded, index-aware query design. Supplying a customer identifier does not authorize broad exposure.

## Complete supplied report inventory
1. Search Consumer
2. Billing Parameters
3. Meter Reading
4. Billing Details
5. Payment Details
6. Customer Data Summary
7. Reference Number History
8. Deferments (CIBS)
9. Reconcile Cases
10. Advocate Efficiency Report
11. Counsel-wise Report
12. Office-wise Tracking
13. Stay Orders > 6 Months
14. Advocate Fees & Advances
15. Monthly Payments Due
16. Pending Cases Report
17. Unattended Cases Report
18. Civil & Criminal by Reference
19. Newly Initiated Reports
20. Assistant Work Report
21. Court Clerk Report
22. Colored Case Report
23. Decided Cases

Module workflows retained: Advocate Panel / Advocate Details; Case Management / Case Details; Direction Cases; Daily Diary; Fee Bill; Party Offices; Court Clerk / Court Clerk Info / Clerk Compliance; Add Court (read-only information only). No separate Consumer Reports section was observed in the LMS menu.

## Delivery gates
A capability is complete only when:
1. Business filters, statuses, date rules, and output columns match the existing LMS report/module.
2. Exact Oracle objects/columns/types are verified; keys are declared or explicitly validated.
3. Display/filter/sort permissions are explicit and sensitive fields excluded or approved.
4. Relationship direction, cardinality, nulls, unmatched rows, and duplicate behavior are measured.
5. Execution supports required query shape with bound parameters, read-only transactions, row/time limits, and index-aware plans.
6. English/Roman Urdu/Urdu, ambiguity handling, follow-up constraints, and multi-condition plans are regression-tested.
7. Representative test cases match existing LMS report results/totals on an authorized read-only test dataset.

## Immediate engineering sequence
1. Freeze opportunistic reference-table expansion. NatureOfCase, NatureOfDispute, CaseStatus and SubdivisionHierarchy already have approved named-workflow mappings; do not add further lookup tables unless a named workflow needs them and delivery gates pass.
2. Confirm exact business definitions and expected columns for P0 case reports.
3. Complete result-integrity handling: parent-key pagination and separate child-result retrieval for direct one-to-many relationships. Implemented and unit-tested; complex/multi-hop fan-out remains blocked.
4. Add report-parity fixtures using approved, non-sensitive test examples.
5. Keep the 19 recorded direct relationships under regression coverage. Any additional relationship requires live read-only integrity checks, correct outer/inner semantics, and adapter tests. All unlisted multi-hop paths remain blocked.
6. Address advocate, direction/compliance, and court-clerk workflows in priority order.
7. Treat customer/billing/CIBS as a separately approved, index-aware workstream.

Metadata discovery passing is not a user-facing capability. Delivery requires the end-to-end gates above.

## LMS-wide UI and schema audit (in progress)

The complete inventory must reconcile the original authenticated LMS UI with the physical Oracle schema and the Smart Search allowlist. This is broader than the existing Case Details field audit and preserves all completed Phase 2/3 work.

- Audit specification: [Complete LMS inventory and reconciliation](complete-lms-inventory-and-reconciliation.md).
- Read-only Oracle export: `scripts/export_oracle_full_schema_inventory.py` — all accessible tables, columns, declared PK/unique/FK constraints, and indexes; metadata only.
- Authenticated UI capture: `scripts/capture_lms_ui_inventory.py` — same-origin navigation pages, visible headings, result-grid headers, form labels, dropdown options, and filter metadata. It does not read business row values or form values, submit forms, or click action buttons. Browser profile and output are local and ignored by Git.
- Tests added for hash-based SPA routes, same-origin navigation, and destructive/export route exclusion. They still require execution on the workstation before acceptance.
- No module is marked complete from a schema-name match alone. UI inventory, exact source mapping, relationship integrity, query behavior, output/export columns, and report parity remain separate evidence gates.
- The first authenticated UI capture contains 35 unique LMS routes, 500 result-column labels, 279 form labels, 94 select controls, and 182 input controls. The refreshed local mapping ledger has 1,056 rows and omits dropdown option values to avoid redistributing large personal-name lists.
- Offline exact-case candidate-to-schema validation is prepared in `scripts/reconcile_lms_ui_oracle_schema.py`. It requires the local mapping CSV and the metadata-only Oracle JSON export; it verifies physical column existence only and does not approve business semantics or exposure. Full physical comparison remains pending because the JSON export itself has not been attached to this audit session.

