# LMS Smart Search — Functional Capability Roadmap

## Phase tracking

- Phase 1 — Business schema discovery: **complete (metadata/catalog scope)**. The read-only refresh inspected 112 Oracle tables across 33 module/report profiles; 59 tables matched at least one profile and 53 had no high-signal match. See [LMS schema discovery matrix](lms-schema-discovery-matrix.md). Report business-rule parity and unresolved source confirmation remain later delivery gates.
- Phase 2 — Search planner and relationship architecture: **implementation complete; live end-to-end search acceptance remains part of Phase 3**. Typed relationship metadata, approved-path validation, many-to-one JOIN execution, direct one-to-many parent-key pagination/child retrieval, bounded result handling, and configurable Oracle per-round-trip timeout are implemented. The automated suite passed 184 tests and 12 subtests; Ruff passed. A live Oracle smoke test confirmed the 30-second pooled-connection timeout and `SELECT 1 FROM DUAL`. Case → AdvocateInformation, Case → CaseProceeding, and Court Clerk → Designation are live-validated and approved with their documented join semantics. Unsupported multi-hop/fan-out shapes remain fail-closed.
- Phase 3 — Case Management end-to-end: **core search, approved Case–Advocate and Case–Proceedings joins, and automated regression substantially implemented**. The latest user-run full suite passed 197 tests and 12 subtests; Ruff passed. Pending Cases report parity remains an explicit open item: Institution Date, Entry Date candidate (`Cases.AddedDatetime`), and Institution + Entry aggregate counts match the LMS; Next Hearing remains unresolved (latest-hearing candidate differs by 94 records alone and 29 with all three date filters). See `docs/lms-case-management-acceptance-plan.md`. Do not restart completed Case Search/join work; close only the outstanding report-specific evidence gates.
- Phase 4 — Advocate, Proceedings, and Direction Cases: **discovery/mappings partly exist; end-to-end acceptance not yet complete**. AdvocateInformation and CaseProceeding mappings and Case joins are already present. AdvocatePayments has a mapped entity and read-only integrity validator. DirectionCases and DirectionCaseActions have mapped entities; DirectionCaseActions has metadata and aggregate relationship validators, but no approved DirectionCaseActions relationship is registered. Next work is to run/review those existing validators, verify field exposure and query behavior, and approve no new joins until live integrity and cardinality checks pass.
- Phases 5–7 — Remaining court-clerk/office, customer/billing/CIBS, and report integration work: not complete.

## Purpose
Prioritize Smart Search by actual LESCO LMS modules and reports. Oracle tables are implementation details, not the product backlog. A table is added only when it supports a named workflow/report and its fields, sensitivity, keys, and required relationships have been reviewed.

This roadmap does not approve relationships by itself. The Oracle adapter executes cross-entity queries only through explicitly approved registry paths. Three relationships are live-approved: Case → AdvocateInformation with LEFT OUTER semantics preserving unmatched cases; Case → CaseProceeding with INNER semantics after all 155,976 proceedings matched and the join returned one row per proceeding; and Court Clerk → Designation with LEFT OUTER semantics preserving all 294 clerk rows. Clerk and designation IDs passed live uniqueness checks but have no declared primary-key constraints. Direct one-to-many execution uses parent-key pagination and bounded child retrieval; unsupported complex paths remain blocked.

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

Readiness: DirectionCases, DirectionCaseActions, Offices, OfficeAddress, and Court Clerk mappings exist. Evidence does not establish all required links. PartyOfficeInstructions and MultiOfcCases remain excluded pending live row/cardinality and field-sensitivity review.

### P2 — Court and court-clerk operations
Modules/reports: Court Clerk; Court Clerk Info; Court Clerk Report; Add Court (read-only information only); Court lookup.

Expected behavior: search approved clerk name, subdivision, designation, and court lookup fields. Clerk mobile numbers and internal user references remain excluded. No Add/Update action is permitted.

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
1. Freeze opportunistic reference-table expansion. Do not add NatureOfCase, NatureOfDispute, Circle, or other lookup tables unless a named P0/P1 workflow needs them and delivery gates pass.
2. Confirm exact business definitions and expected columns for P0 case reports.
3. Complete result-integrity handling: parent-key pagination and separate child-result retrieval for direct one-to-many relationships. Implemented and unit-tested; complex/multi-hop fan-out remains blocked.
4. Add report-parity fixtures using approved, non-sensitive test examples.
5. Validate and enable one relationship at a time only after live read-only integrity checks, correct outer/inner semantics, and automated adapter tests pass. Case–Advocate, Case–CaseProceeding, and Court Clerk–Designation are approved; all other relationships remain held pending validation.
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

