# LMS Smart Search — Functional Capability Roadmap

## Phase tracking

- Phase 1 — Business schema discovery: **complete (metadata/catalog scope)**. The read-only refresh inspected 112 Oracle tables across 33 module/report profiles; 59 tables matched at least one profile and 53 had no high-signal match. See [LMS schema discovery matrix](lms-schema-discovery-matrix.md). Report business-rule parity and unresolved source confirmation remain later delivery gates.
- Phase 2 — Search planner and relationship architecture: **implementation present; latest CI verified** (Ruff clean, 401 passed, 18 subtests passed on 2026-12-30). The current registry contains 19 evidence-backed direct relationships. LEFT OUTER joins preserve the declared left entity; INNER joins are executable in either direction; unlisted multi-hop paths remain blocked. The user's last local baseline before this update was 329 passed and 18 subtests passed, with Ruff clean; that result does not cover the current unpulled changes.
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
- Offline exact-case candidate-to-schema validation is prepared in `scripts/reconcile_lms_ui_oracle_schema.py`. It requires the local mapping CSV and the metadata-only Oracle JSON export; it verifies physical column existence only and does not approve business semantics or exposure. The metadata-only JSON export was subsequently located and reconciled; see the 2026-12-30 UI/Oracle checkpoint below and `docs/lms-ui-oracle-audit-2026-12-30.md`.

## Verified UI/Oracle reconciliation checkpoint — 2026-12-30

The source artifacts were located in the project Library and cross-checked together; see [LMS UI-to-Oracle Physical Reconciliation](lms-ui-oracle-audit-2026-12-30.md).

- Authenticated UI capture: 37 pages captured; 35 unique routes in the 1,056-row reconciliation ledger; 500 grid headers, 279 form labels, 94 select controls, 182 input controls, and one explicit capture-gap row.
- Oracle metadata export: 112 tables and 1,550 columns from `ALL_TABLES`, `ALL_TAB_COLUMNS`, `ALL_CONSTRAINTS`, and `ALL_INDEXES`; no business rows selected and no schema changes made.
- Exact-case physical-column check: all 380 table/column candidate pairs in the UI ledger exist in the physical Oracle export. This is existence validation only, not business-source or relationship approval.
- Physical coverage: 226 columns are currently allowlisted; 1,324 columns remain outside the registry and not exposed.
- Task 2 remains in progress because select option values, hidden/conditional controls, tabs/modals and export columns still need authenticated reconciliation.
- Task 3 remains in progress because business semantics, keys/cardinality, lookup labels, unmatched/duplicate behavior and relationship authorization still need validation.
- Task 5 remains in progress because each eligible field still needs filter/operator/type coverage; physical column existence does not grant filterability.
- CI run 287 at commit `5179cfaf93cdaa9fa6faebcf48452c8a360d1cb8`: Ruff passed and the complete pytest step passed. This confirms repository regression checks only; it does not establish Oracle live parity or production authentication.


## Eight-task delivery ledger (authoritative checkpoint — 2026-12-30)

This ledger prevents metadata discovery, partial code, or unit tests from being mistaken for end-to-end LMS parity. A task is complete only when its acceptance evidence is attached and verified.

| Task | Scope | Current status | Evidence still required to close |
|---|---|---|---|
| 1. Repository and integration audit | Architecture, runtime, original LMS integration, configuration, operational dependencies | **In progress** | BSS backend contract, production deployment configuration, and authenticated LMS integration review |
| 2. Original LMS inventory | Every accessible module, screen, form field, dropdown, report filter, grid column, and export column | **In progress** | Re-run authenticated UI capture against the current LMS; reconcile every captured field and option, including tabs/modals not in the current crawl |
| 3. Oracle schema and relationships | Physical columns/types/keys, lookup labels, cardinality, nulls, unmatched rows, duplicate behavior | **In progress** | Attach the current metadata-only Oracle export and run the complete physical-column audit; close every UI-backed field mapping and relationship evidence row |
| 4. Business rules and report parity | Shared LMS predicates, location scoping, status/date semantics, totals, report formulas | **Partially implemented from Developer Guide; parity blocked** | Verify Archived/Initiated predicates against original CaseRules; implement and verify Unattended/Decided/Office-wise report calculations; obtain location-scope and report fixtures |
| 5. Deep filtering and query execution | Any eligible field, AND/OR combinations, related entities, null/date/numeric/text operators, sorting, bounds | **Registry field/operator validation CI-verified; Oracle execution acceptance open** | Reconcile eligible fields against the complete Task 2 inventory; test approved relationship paths; verify Oracle query plans and live read-only result parity |
| 6. Results and UI fidelity | Full details, original labels/lookups, sensitive authorized display, pagination, exports | **Partial** | Complete screen-by-screen projection/export reconciliation and role-based display checks against original LMS |
| 7. Security and regression | LMS identity, role/location authorization, prompt isolation, injection, read-only Oracle, tests | **Partial; production blocked** | Original LMS SSO/session contract and server-side location/role scope; full test suite and security regression pass |
| 8. Final reconciliation and release | End-to-end comparison, acceptance evidence, documentation, release | **Not started** | All prior tasks closed; live read-only report parity and clean CI |

### Confirmed engineering safeguards

- Oracle transactions are configured read-only; database credentials must also have SELECT-only grants.
- Search fields, filters, sorts, and joins are controlled by the reviewed schema registry and bound SQLAlchemy expressions.
- The planner receives masked sensitive identifiers; trusted Python restores exact values only for mapped filter conditions.
- Direct one-to-many relationships use bounded parent-key pagination and separate child retrieval; unapproved multi-hop paths remain blocked.
- Office-wise tracking remains fail-closed while Linked-office semantics and the Directions Awaited status/source are unresolved. Its current-proceeding selector now requires CaseProceeding.HearingDateStatus = 1; this is a code correction, not report-parity acceptance.
- Standalone authentication now rejects all local credentials; the login screen is blocked until the original BSS `auth:sanctum` session is integrated. This is fail-closed, not completed SSO. Application configuration now rejects SQLite unless `APP_ENV=test`; the test fixture uses only `sqlite:///:memory:`. SQLite ORM code remains a test adapter and is not selectable in development or production application runtime. Oracle still requires `SET TRANSACTION READ ONLY` plus SELECT-only database grants.
- A new Oracle-registry regression test iterates every field marked filterable and validates its type-specific operators and values. This covers approved registry filters; it does not approve fields outside the registry or establish Oracle live-query parity.

### External evidence required to finish without guessing

The Smart Search repository does not contain the original BSS authentication and authorization implementation. The following source files or their exact equivalents are required to implement and verify production integration:

- Modules/Lms/Support/CaseRules
- Modules/Lms/Support/LmsArea and partyOfficeScope
- CaseController (including authenticated case-search/detail endpoints)
- AmendmentReport and relevant report query/controller sources
- Routes/api.php and the LMS authentication/session middleware
- Current authenticated UI capture and metadata-only Oracle schema export from the same test environment

Until these are supplied or found in an accessible BSS repository, SSO, role scope, location scope, and exact report formulas must remain explicit blockers—not approximations.
- Latest verified CI: run 307, commit `7791de6e8feba182779a20f24ec5ef899509777e`; Ruff passed and the full suite passed (**401 passed, 18 subtests passed**). The new Oracle registry-wide test validates every field marked filterable against its supported type-specific operators. It does not prove Oracle execution parity or authorize fields not in the registry.
- LMS rule implementation checkpoint: Archived Cases now applies status 12, no assigned advocate, and both InstitutionDate and AddedDatetime earlier than the day after the three-calendar-month cutoff; Initiated Cases applies status 12 with no assigned advocate. The cutoff is calculated using Asia/Karachi local date. Tests cover these predicates and month-end boundaries. This is Developer Guide implementation evidence, not original controller/CaseRules parity.
- Explicit remaining report gap: the Unattended Cases and Decided Cases screen functions currently project columns but do not enforce their complete status/current-proceeding criteria. The Oracle adapter's current one-to-many path only supports a single relationship and two entities, while these screens project multiple lookup relationships plus CaseProceeding. Do not accept those reports as complete until the query shape is implemented safely.
- Latest verified CI: run 322, commit `84af6282b179f08f928a128b5b085b181a2eb869`; Ruff passed and the full suite passed (**403 passed, 18 subtests passed**).

## Role- and position-based full-record visibility (mandatory authorization gate)

Full-record visibility is not a global Smart Search setting. Some explicitly authorized LMS positions and administrators may receive the complete original-LMS record projection, including sensitive fields where the original LMS permits that role to view them. Other users receive only the fields allowed by their original LMS permissions. The same policy must be enforced server-side for search results, detail views, filters, sorting, and exports; hiding a field in the UI is not authorization. A hidden field must not become readable merely because a user filters on it. The LLM must never receive actual record values or sensitive identifiers.

### Designation-table finding — do not conflate clerk and employee designations

The currently approved TBL_CourtClerkDesignation mapping and its live-validated LEFT OUTER relationship are specifically for TBL_CourtClerk.DesignationId → TBL_CourtClerkDesignation.CourtClerkDesignationId. This proves the Court Clerk report lookup only. It does not prove that this table stores LMS employee positions or controls record visibility. The current Users mapping exposes only UserId and UserName; authentication/session/token tables are excluded from the search registry. No user-to-employee-designation or designation-to-permission relationship is currently approved.

Before implementing privileged full-record access, identify the exact original LMS/BSS identity claims and server-side permission source, then verify the user/employee/designation/role/location relationships and their cardinality against read-only metadata and authorized examples. Reuse the original LMS module/route permissions, CaseRules, partyOfficeScope() and caseVisibleTo() behavior. BSS location scope is a separate authorization dimension and must not be inferred from designation alone. Administrators and privileged positions must be explicit permission grants derived from the original authorization system, not hard-coded title strings or assumptions. Until this contract is available and verified, fail closed: do not grant expanded visibility based on a designation name or client-supplied role.

Acceptance evidence required: role/position matrix approved against original LMS behavior; verified identity and designation source; role × field display/filter/sort/export tests; location-scope tests; negative tests for spoofed roles and hidden-field inference; and confirmation that no record values enter LLM prompts. This gate is part of Tasks 1, 6 and 7 and blocks production release.

## Authorization-schema investigation — 2026-12-30

The Oracle object catalog confirms these LMS authorization candidates exist in the schema inventory: `ROLES`, `ROLE_HAS_PERMISSIONS`, `PERMISSIONS`, `MODEL_HAS_ROLES`, `MODEL_HAS_PERMISSIONS`, `USERROLE`, `MENU_ROLE`, `USERS`, and `Users`. They remain excluded from general business search. `ROLES` + `ROLE_HAS_PERMISSIONS` are the likely role-to-permission layer, but do not alone establish which role belongs to the authenticated LMS user. `MODEL_HAS_ROLES` may provide a polymorphic assignment bridge; this must be verified from exact physical columns and the original LMS auth implementation. `USERROLE` and menu-role mappings must not be assumed equivalent to route/module permissions.

Added `scripts/inspect_oracle_authorization_schema.py`, a metadata-only, read-only inspection for exact columns, declared keys, and foreign keys across the candidate authorization and designation objects. Run locally with Oracle configured: `uv run python scripts/inspect_oracle_authorization_schema.py > .local_audit/authorization_schema.txt 2>&1`. It selects no user/role/permission rows and enables no tables. Use its output to determine the actual assignment model; then verify the corresponding original LMS/BSS middleware and role/permission checks. Do not implement or grant full-record access until identity binding, permission semantics, and location scope are proven. The current Smart Search authentication boundary still rejects standalone credentials and the BSS Sanctum/session integration remains outstanding.

This finding advances discovery only. It does not close Tasks 1, 6 or 7, does not approve any auth-table joins, and does not change the fail-closed visibility policy.


## Superseding Oracle authorization metadata result — 2026-12-30

The local Oracle metadata-only inspection has now been executed against schema owner `LMS`. This exact-name inspection supersedes the earlier object-catalog assumptions in the preceding authorization investigation section:

- The exact candidate objects `ROLES`, `ROLE_HAS_PERMISSIONS`, `PERMISSIONS`, `MODEL_HAS_ROLES`, `MODEL_HAS_PERMISSIONS`, and `USERROLE` were **not found under those exact names**. Do not implement or document them as confirmed LMS authorization tables.
- Physical table `Users` exists with `UserId`, `UserName`, `FullName`, `DesignationId`, `CircleCode`, `DivisionCode`, `SubDivisionCode`, `UserRoleId`, and `UserStatus`, among other columns. No declared PK or FK constraints were reported.
- Physical table `Designation` exists with `DesignationId`, `OfficeId`, `DesignationName`, and `UserType`; no declared PK or FK constraints were reported.
- Physical table `Menu_Role` exists with `Menu_Role_Id`, `DesignationId`, `MenuId`, and `IsAccess`; no declared PK or FK constraints were reported.
- Physical table `Menu` exists with `MenuId`, `ParentId`, `MenuName`, `PageUrl`, `SortOrder`, and `IsActive`; no declared PK or FK constraints were reported.
- Candidate logical joins are `Users.DesignationId → Designation.DesignationId`, `Menu_Role.DesignationId → Designation.DesignationId`, and `Menu_Role.MenuId → Menu.MenuId`. These are not approved relationships: validate uniqueness, nulls, orphan rows, and original LMS behavior first.
- `Users.UserRoleId` exists, but its meaning and relationship are unknown. Do not equate it with administrator status or full-record privilege.
- `Menu_Role.IsAccess` appears to be a menu-access flag. Menu visibility/access does not prove field-level, record-level, or export permissions.
- The inspection selected no user, designation, role, menu, or permission rows. It proves physical metadata only, not which designations are administrators or may see full records.
- Mixed-case physical object names reported by Oracle are `Users`, `Menu_Role`, `Menu`, and `Designation`.

Next step: prepare a separate, strictly read-only and narrowly scoped Oracle audit of aggregate counts and non-sensitive authorization metadata only. Do not retrieve passwords, emails, contact details, usernames, or identifiable user rows. Establish key uniqueness and orphan counts for the candidate joins; summarize distinct designation IDs and non-sensitive designation names; summarize `Menu_Role.IsAccess` by designation/menu and `Menu.PageUrl`; and profile `Users.UserRoleId` only as distinct non-null numeric values/counts, without associating them with identifiable users. Keep the audit output out of Smart Search and the LLM. Then compare the route/menu map with authenticated LMS behavior and actual server-side middleware/controller checks.

Full-record access remains fail-closed until the original LMS proves the required role/position privilege and record/location scope. This metadata result does not approve candidate joins, prove user-to-session binding, establish field-level permissions, or close Tasks 1, 6, or 7.


## Authorization audit interpretation — aggregate results and Developer Guide (2026-12-30)

The local aggregate-only Oracle audit has now been received and reviewed. It reports 342 rows in `Users`, 17 in `Designation`, 234 in `Menu_Role`, and 28 in `Menu`. All 342 user rows have a non-null `DesignationId`, spanning 16 distinct designations, with zero orphan designation references. All 17 designation IDs and all 28 menu IDs are unique/non-null. The 234 `Menu_Role` mappings have zero orphan designation references and one orphan menu reference (`MenuId=2016`). `Users.UserRoleId` is 0 for 306 rows; 36 rows have NULL. No individual user rows or identifying user details were selected.

The output shows designation-specific legacy menu visibility, not record- or field-level authorization. Examples include broad `IsAccess=1` menu mappings for DesignationId 9 (ITD), while several other designations have narrower menus. DesignationId 16 (Admin Director) has no mapping rows in the captured output. Do not infer administrator status or full-record visibility from designation names or menu breadth. The single orphan MenuId=2016 and absent mapping rows for some designations must be understood before treating this as a complete legacy menu matrix.

**Important schema boundary:** the LMS Developer Guide states that BSS and LMS use separate Oracle sessions; BSS owns users/roles/audit data. It describes current permissions as BSS-admin-managed Spatie roles and LMS permissions (for example `lms.cases.edit`), with backend route permission middleware and location limits applied separately by `LmsArea` / `partyOfficeScope()`. It identifies `LmsUser` as the signed-in identity/role/advocate/location context. Therefore the earlier exact-name LMS-schema inspection finding that `ROLES`, `ROLE_HAS_PERMISSIONS`, `PERMISSIONS`, `MODEL_HAS_ROLES`, and `MODEL_HAS_PERMISSIONS` were absent does **not** establish that these BSS authorization objects do not exist: they may belong to the separate BSS schema/session. Older schema inventory evidence lists role pivot objects, consistent with this schema-boundary explanation. Do not search for or query those objects in the LMS schema and conclude global absence.

The LMS legacy `Users.DesignationId` / `Menu_Role` / `Menu` data is a separate legacy page-menu access model. It is not the modern BSS identity or permission authority and must not be used as a substitute for BSS session claims or route permissions. The guide's role examples (superadmin/admin, legal-directorate, legal-officer, legal-assistant, xen/sdo/SE, court clerk, advocate, csd, etc.) and permission examples are useful architecture evidence, but they do not by themselves define Smart Search's field-level full-record policy. In particular, "all cases" location visibility is not the same as permission to view every field.

**Next implementation path:** integrate Smart Search with the authenticated BSS/Sanctum identity and obtain the server-verified LMS role/permission context through the supported BSS boundary. Enforce explicit module/action permissions and location scope server-side; do not accept client-supplied role/designation values. Define full-record field grants only from an explicit approved permission/position matrix confirmed against original LMS behavior. Apply the same authorization to result projections, detail views, filter/sort eligibility, and exports; hidden fields must not be inferable through filters. Keep record values and sensitive identifiers out of LLM prompts. The LMS aggregate audit is complete; do not repeat it unless a specific discrepancy needs a targeted check. Tasks 1, 6, and 7 remain open pending verified BSS identity/permission integration and field-level policy.
