# LMS Smart Search — Functional Capability Roadmap

## Phase tracking

- Phase 1 — Business schema discovery: **complete (metadata/catalog scope)**. The read-only refresh inspected 112 Oracle tables across 33 module/report profiles; 59 tables matched at least one profile and 53 had no high-signal match. See [LMS schema discovery matrix](lms-schema-discovery-matrix.md). Report business-rule parity and unresolved source confirmation remain later delivery gates.
- Phase 2 — Search planner and relationship architecture: **implementation present; latest CI verified** (Ruff clean, 505 passed, 22 subtests passed on 2026-12-31). The current registry contains 19 evidence-backed direct relationships. LEFT OUTER joins preserve the declared left entity; INNER joins are executable in either direction; unlisted multi-hop paths remain blocked. The Oracle adapter accepts the exact deterministic NULL-scan shape over all displayable physical fields while preserving the generic 20-filter cap, and supports the complete Case Details projection up to 120 columns. The user's last local baseline before this update was 329 passed and 18 subtests passed, with Ruff clean; that result does not cover the current unpulled changes.
- Phase 3 — Case Management end-to-end: **core search and captured report projections are implemented; business-rule parity remains open**. Pending Cases status predicate is count-reconciled as `Cases.CaseStatusId NOT IN (10, 11)` (LMS total 34,375). Institution/Entry/Next Hearing date-filter basis and boundaries, latest-hearing selection, and ordering still require validation. The separate /upto-1lac summary route's three aggregate tables are not implemented pending verified aggregate sources/formulas; its detail route uses the 35-column Case Details grid. Do not restart completed Case Search/join work; close only the outstanding report-specific evidence gates.
- Phase 4 — Advocate, Proceedings, Direction Cases, and court operations: **mappings and direct relationships exist; screen/report acceptance remains incomplete**. AdvocatePayments, DirectionCases, DirectionCaseActions, PartyOfficeInstructions and MultiOfcCases have reviewed direct relationships in the registry. Advocate Efficiency now preserves its captured columns, but Station and aggregate metrics remain NULL until their source logic is verified. Next work is to verify full field exposure, filters and report behavior; do not infer additional joins.
- Phases 5–7 — Remaining court-clerk/office, customer/billing/CIBS, and report integration work: not complete.

## Latest security hardening — 2026-12-31

The Streamlit search and pagination boundaries now catch unexpected exceptions as well as known database, provider, and validation failures. Known application `ValueError` messages remain actionable; unclassified exception types are rendered as a generic failure so connection strings, secrets, driver internals, or unexpected values cannot leak into chat. Pagination failures retain the existing generic page-load message. Regression coverage verifies unexpected runtime and type errors are opaque. This is UI error-containment hardening, not a substitute for the still-required BSS identity, field-permission, and location-scope integration.

## Authentication investigation — 2026-12-31

The Smart Search login is currently **not implemented**: `app/security/authentication.py` deliberately rejects standalone credentials, and the Streamlit dashboard has no trusted BSS-session handoff. The LMS test-schema aggregate audit found legacy `Users`, `Designation`, `Menu_Role`, and `Menu` records; these do not prove current BSS credentials or Spatie grants. The Developer Guide distinguishes the old mixed-case `"Users"` table from current BSS-managed users, roles, permissions and sessions, and describes BSS Sanctum authentication, module permission checks, and separate LMS/BSS Oracle sessions.

A metadata-only discovery utility, `scripts/discover_oracle_authorization_schema.py`, now searches schemas visible to the configured read-only Oracle account for the complete BSS Spatie core (`users`, `roles`, `permissions`, `model_has_roles`, `role_has_permissions`) separately from the legacy LMS quartet. It reads no user, password, token, role-assignment or permission rows. CI tests ensure the legacy LMS tables cannot be misclassified as a complete BSS authorization schema. This identifies the correct schema candidate; it does not authenticate users or replace the required BSS login/session/2FA contract.

### Authentication integration boundary clarification — 2026-12-31

The deployment architecture is BSS portal → LMS microservice → Smart Search microservice. Smart Search must not create a separate production login or duplicate BSS credential, 2FA, or token-verification flows. When embedded in LMS, it will consume the authenticated identity and authorization context supplied by the trusted LMS/BSS integration boundary; server-side field permissions and organizational scope remain enforced within Smart Search.

The development team has confirmed that the effective "who can see whom/what" rules are defined by the existing database-backed permission roles, and test users can be provisioned through the real BSS/LMS setup against the test database. These existing role and permission assignments are the authorization source of truth; Smart Search must not invent local roles, hard-code administrator/employee visibility, or substitute a new permission model.

Implementation must consume the authenticated principal and effective permissions from the trusted BSS/LMS integration boundary, then enforce them server-side for entity access, row/office scope, field display, filtering, sorting, pagination, detail views and exports. The exact permission tables, role/user linkage, module/action semantics, and field/record scope rules must be confirmed from the actual test database and existing LMS/BSS code before writing their SQL or translating them into policy. The earlier legacy Users/Designation/Menu_Role/Menu aggregate audit is not proof that those legacy tables fully represent current permissions; likewise, the presence of BSS Spatie tables alone is not proof of the complete LMS authorization contract.

Do not create synthetic Smart Search users or trust browser-supplied roles/scopes. Keep the standalone boundary fail-closed until the trusted BSS/LMS test-session handoff is wired. Once implementation is ready, provision multiple test users through the existing BSS/test-database process and verify that each sees exactly the records and fields allowed by its database role. Test-user creation and final role-by-role acceptance testing are deferred to that final verification stage; they are not a reason to pause implementation of other verified work.

### Database-backed permission model clarification — 2026-12-31

The development team has confirmed that existing database permission roles define which users may see which records and fields. The database role/permission assignments—not Smart Search-local role names—are authoritative. Smart Search must enforce the effective permissions consistently across entity/module access, row and office scope, displayed fields, filters, sorts, pagination, details and exports.

The exact current permission schema and evaluation semantics still need to be traced from the test database and the existing BSS/LMS implementation before writing authorization SQL. Do not assume that the legacy LMS Users/Designation/Menu_Role/Menu tables are the complete current model, and do not assume that a generic BSS Spatie schema alone captures LMS-specific module permissions or `LmsArea` / `partyOfficeScope()` restrictions. The trusted integration must supply an authenticated principal/context; Smart Search must fail closed if it is absent or stale.

Test users can be provisioned through the existing BSS/LMS test environment. Defer creating them until the implementation is ready, then run role-by-role positive and negative acceptance tests against real database assignments. This removes the earlier username-format/test-identity uncertainty as a reason to wait; it does not authorize fake local roles or a separate production login.

### Oracle authorization discovery lint/CI repair — 2026-12-31

- Corrected deferred metadata calls so each inspector method is invoked with the current table and schema rather than closures over loop variables.
- Kept per-category metadata failure isolation while making the broad exception handling explicit to Ruff.
- Removed obsolete import lint suppressions.
- GitHub Actions run `52922530919` at commit `9c20f3b4affb10295a35d3290d93846e8544df10` passed: Ruff clean; **546 passed, 22 subtests passed**.
- This restores the automated quality gate for the discovery utility. It does not authenticate users or validate live BSS/LMS permissions.

## Purpose
Prioritize Smart Search by actual LESCO LMS modules and reports. Oracle tables are implementation details, not the product backlog. A table is added only when it supports a named workflow/report and its fields, sensitivity, keys, and required relationships have been reviewed.

This roadmap does not approve relationships by itself. The Oracle adapter executes cross-entity queries only through explicitly approved registry paths. The current 19 direct approved edges are recorded in `ORACLE_RELATIONSHIPS`: `case_advocate`, `case_proceedings`, `court_clerk_designation`, `case_status_lookup`, `proceeding_case_status_lookup`, `case_entered_by_user`, `case_subdivision_hierarchy`, `case_nature_of_case_lookup`, `case_nature_of_dispute_lookup`, `direction_case_court`, `direction_case_office`, `direction_case_source_case`, `direction_case_action_parent`, `direction_case_action_office`, `advocate_payment_advocate`, `advocate_payment_case`, `party_office_instruction_address`, `multi_office_case_case`, and `multi_office_case_address`. Each edge carries its evidence and join semantics. Direct one-to-many execution uses parent-key pagination and bounded child retrieval; unlisted multi-hop/fan-out paths remain blocked. Deterministic NULL-field retrieval uses a separate bounded validation path over displayable physical fields; ordinary planner requests retain 20 conditions per table and 50 per plan. Oracle Consumer Profile NULL scans require an exact indexed Reference No or Customer ID anchor.

## Product rules
1. Preserve existing LMS login/authorization and ordinary manual filters/reports.
2. Accept natural-language English, Roman Urdu, and Urdu; users must not need Oracle names.
3. Support combinations of approved fields/conditions. Customer Profile identifiers are for identity resolution, not a whitelist of searchable fields.
4. Clarify only genuine ambiguity and retain constraints across turns.
5. Never infer joins from similar column names. Validate cardinality, nulls, unmatched rows, and duplicates.
6. Never send actual CNIC, NTN, contact, bank-account, email, IP-address, credential, token, or other sensitive identifier values to the LLM. Result display, detail, filtering, sorting, and export must follow the original LMS role/position field permissions: authorized users may see sensitive Advocate fields when the original LMS UI permits them; unauthorized fields must be excluded consistently and must not be inferable through filters, sorting, counts, or exports. Credentials, session tokens, and secrets are never displayable. Unapproved customer/billing fields remain unavailable until their separate approval gate is satisfied.
7. Keep Oracle read-only and bounded. No unbounded scans of large AMS/CIBS tables.

## Smart Search scope correction — 2026-12-31

Smart Search delivery is limited to **read/search/report capabilities**. The authenticated UI inventory, field labels, grid headers, filters, controls, and mapping ledger already captured are existing evidence and must be reused; do not schedule a blanket recapture or re-audit of completed inventory. Reopen a capture only for a specifically identified unresolved read-side gap (for example, a missing result header, report output, lookup semantics, or a hidden search filter).

Add-only/create-entry workflows are **out of scope** as standalone Smart Search modules. In particular, do not implement Add Advocate or Add Case creation, and do not treat the Add Court form as a Smart Search deliverable. A read-only list/detail/search capability on a route that also contains an add form may remain in scope; exclude only its create/update actions. Existing add-form labels may remain in the historical inventory as evidence but are not delivery work.

Deep filtering is a core acceptance requirement for every in-scope read/search/report entity: natural-language requests must resolve to any eligible, registered field—not merely the original visible filter controls. For each eligible field, verify its data type, supported operators, value normalization, filter/sort permissions, relationship path, Oracle SQL translation, bound parameters, and bounded execution. Non-displayable fields may be filter-only only where the original LMS permissions explicitly allow it; unauthorized fields must not be inferable through filters, sorting, counts, or exports. Never broaden scope by exposing unreviewed physical columns or inventing joins.

The current automated coverage already exercises the supported operator matrix for every registered Oracle filterable field and deterministic NULL predicates for every physical filterable field. Do not recreate those tests; extend them only when a concrete gap is found. The remaining delivery work is business/report parity, complete read-side field and permission reconciliation, approved relationships, and trusted LMS/BSS identity-context integration. Real username/test-account validation remains blocked on the development team's actual contract.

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

Readiness: Consumer Profile is partially integrated: the 19-column `TBL_CUSTOMERS` mapping is present, and exact Reference No / Customer ID searches are implemented; `CUSTOMERID` is confirmed as an enabled, validated primary key. CNIC, Old Reference No, NTN No and Meter Number remain unsupported pending exact source/index and privacy validation. The Oracle adapter also independently requires an exact Reference No or Customer ID in mandatory filters for every Consumer query; an OR-only identity condition does not qualify. The other customer/billing reports remain held until their exact fields, sources, joins, query plans and business rules are verified. Large AMS/CIBS tables require bounded, index-aware query design. Reconcile Cases CIBS aggregate fields are now restricted by both the plan validator and Oracle adapter to the dedicated Reconcile Cases base/title, preventing those virtual filter/sort fields from entering generic Cases SQL. CI now compiles filter and sort SQL for every registered CIBS aggregate field and verifies values remain bound parameters. The dedicated adapter route now runs its own validation before the report SQL executes. Supplying a customer identifier does not authorize broad exposure.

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
- The capture now records exact dropdown option labels/values and disabled state, metadata for hidden/conditional controls, tab labels/state, and dialog labels. It still does not read entered or selected form values. The start URL is redacted in the output. A fresh authenticated workstation capture and manual review are still required; raw option lists may contain personal-name values and must remain local. Hidden/inactive table and grid headers are also inventoried when their DOM is present without activating the tab. Hash-router navigation paths are preserved for crawling, destructive/export hash routes are blocked, and numeric IDs are redacted before links are written to the audit artifact.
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
- Task 2 remains in progress: the capture tool now records select option values, hidden/conditional control metadata, tabs and dialogs, but the current 2026-12-30 capture must be refreshed and reconciled; export columns still require separate safe inspection.
- Task 3 remains in progress because business semantics, keys/cardinality, lookup labels, unmatched/duplicate behavior and relationship authorization still need validation.
- Task 5 remains in progress. Every registered Oracle filterable field now has operator/type validation coverage, and every non-virtual physical filter field is compiled through the Oracle SQL expression builder in CI. CIBS virtual fields are restricted to the dedicated Reconcile Cases route. Live Oracle execution, query-plan/index checks, role-based field authorization, and result-level acceptance remain open; physical column existence does not grant filterability.
- CI run 287 at commit `5179cfaf93cdaa9fa6faebcf48452c8a360d1cb8`: Ruff passed and the complete pytest step passed. This confirms repository regression checks only; it does not establish Oracle live parity or production authentication.


## Eight-task delivery ledger (authoritative checkpoint — 2026-12-30)

This ledger prevents metadata discovery, partial code, or unit tests from being mistaken for end-to-end LMS parity. A task is complete only when its acceptance evidence is attached and verified.

| Task | Scope | Current status | Evidence still required to close |
|---|---|---|---|
| 1. Repository and integration audit | Architecture, runtime, original LMS integration, configuration, operational dependencies | **In progress** | BSS backend contract, production deployment configuration, and authenticated LMS integration review |
| 2. Original LMS inventory | Every accessible module, screen, form field, dropdown, report filter, grid column, and export column | **In progress** | Re-run authenticated UI capture against the current LMS; reconcile every captured field and option, including tabs/modals not in the current crawl |
| 3. Oracle schema and relationships | Physical columns/types/keys, lookup labels, cardinality, nulls, unmatched rows, duplicate behavior | **In progress** | Attach the current metadata-only Oracle export and run the complete physical-column audit; close every UI-backed field mapping and relationship evidence row |
| 4. Business rules and report parity | Shared LMS predicates, location scoping, status/date semantics, totals, report formulas | **Partially implemented from Developer Guide; parity blocked** | Verify Archived/Initiated/Unattended/Decided predicates against original CaseRules and live report totals; finish Office-wise calculations after linked-office and direction semantics are evidenced; obtain location-scope and report fixtures |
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
- UI result-page retrieval now rejects offsets above the Oracle adapter's 100,000-row offset ceiling before calling the data layer. This closes a UI-path gap where a forged or stale page offset could bypass the adapter's intended bounded paging contract; regression coverage verifies the data layer is not called for an out-of-range offset.
- Result-page failures now show a fixed user-safe message rather than raw SQLAlchemy/Oracle exception text, preventing internal database diagnostics from being exposed in the chat UI. Regression coverage protects the message from including Oracle/SQL details.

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
- Unattended Cases and Decided Cases now have server-authored status predicates; Unattended also uses the marked-current-proceeding LEFT OUTER query path. These are Developer Guide implementation milestones, not original BSS/Oracle report-parity acceptance. Remaining gaps are exact date/decision-status UI semantics, current-marker validation, output relationship completeness, and live total comparison.
- Latest verified CI: run 322, commit `84af6282b179f08f928a128b5b085b181a2eb869`; Ruff passed and the full suite passed (**403 passed, 18 subtests passed**).

## Role- and position-based full-record visibility (mandatory authorization gate)

Full-record visibility is not a global Smart Search setting. Some explicitly authorized LMS positions and administrators may receive the complete original-LMS record projection, including sensitive fields where the original LMS permits that role to view them. Other users receive only the fields allowed by their original LMS permissions. The same policy must be enforced server-side for search results, detail views, filters, sorting, and exports; hiding a field in the UI is not authorization. A hidden field must not become readable merely because a user filters on it. The LLM must never receive actual record values or sensitive identifiers.

### Designation-table finding — do not conflate clerk and employee designations

The currently approved TBL_CourtClerkDesignation mapping and its live-validated LEFT OUTER relationship are specifically for TBL_CourtClerk.DesignationId → TBL_CourtClerkDesignation.CourtClerkDesignationId. This proves the Court Clerk report lookup only. It does not prove that this table stores LMS employee positions or controls record visibility. The current Users mapping exposes only UserId and UserName; authentication/session/token tables are excluded from the search registry. No user-to-employee-designation or designation-to-permission relationship is currently approved.

Before implementing privileged full-record access, identify the exact original LMS/BSS identity claims and server-side permission source, then verify the user/employee/designation/role/location relationships and their cardinality against read-only metadata and authorized examples. Reuse the original LMS module/route permissions, CaseRules, partyOfficeScope() and caseVisibleTo() behavior. BSS location scope is a separate authorization dimension and must not be inferred from designation alone. Administrators and privileged positions must be explicit permission grants derived from the original authorization system, not hard-coded title strings or assumptions. Until this contract is available and verified, fail closed: do not grant expanded visibility based on a designation name or client-supplied role.

Acceptance evidence required: role/position matrix approved against original LMS behavior; verified identity and designation source; role × field display/filter/sort/export tests; location-scope tests; negative tests for spoofed roles and hidden-field inference; and confirmation that no record values enter LLM prompts. This gate is part of Tasks 1, 6 and 7 and blocks production release.

## Authorization integration checkpoint — 2026-12-30

### Verified LMS-schema evidence
The exact-name metadata inspection and aggregate-only audit were executed against schema owner `LMS`. Physical objects are `Users`, `Designation`, `Menu_Role`, and `Menu`; the exact-name candidates `ROLES`, `ROLE_HAS_PERMISSIONS`, `PERMISSIONS`, `MODEL_HAS_ROLES`, `MODEL_HAS_PERMISSIONS`, and `USERROLE` were not found in this schema. This is not evidence that they are absent from BSS, which uses a separate Oracle session/schema.

Aggregate results: 342 `Users` rows, 17 `Designation` rows, 234 `Menu_Role` mappings, and 28 `Menu` rows. All 342 user rows have a non-null designation reference, with zero orphan designation references. Designation and menu IDs are unique/non-null. There is one orphan menu reference (`MenuId=2016`). `Users.UserRoleId` is 0 for 306 rows and NULL for 36. No individual user records or identifying details were selected.

These are legacy designation-to-menu visibility data, not modern BSS route permissions, record visibility, or field-level authorization. Do not infer administrator/full-record privileges from designation names, menu breadth, or `UserRoleId`. The legacy LMS auth tables remain excluded from Smart Search's business registry.

### Verified BSS/LMS application contract
The LMS Developer Guide establishes that:
- BSS and LMS use separate Oracle sessions; BSS owns user, role, and audit data.
- Authentication is `auth:sanctum`; LMS module access is `module.access:lms`.
- Route-level permissions use the LMS permission middleware (for example `lms.cases.edit`).
- `LmsUser` provides signed-in identity, roles, linked advocate, and location context.
- `LmsArea` / `partyOfficeScope()` apply location restrictions separately from action permissions.
- Backend enforcement is authoritative; frontend menu hiding is not a security boundary.

The current Smart Search `authenticate()` intentionally rejects standalone credentials. This is correct fail-closed behavior until a trusted BSS session-validation/API contract is wired. Do not add local passwords, trust browser-supplied role/designation claims, or connect directly to guessed BSS role tables.

### Implementation boundary and remaining acceptance
The current repository does not contain the BSS Sanctum middleware/session-validation implementation or a verified BSS endpoint for exchanging/validating the session. Therefore this repository alone cannot complete production SSO/authorization integration. The required integration contract must be supplied by the BSS application owner or implemented in the BSS repository: validate the existing authenticated session server-side and provide a signed/otherwise trusted principal context containing subject, active status, LMS module access, explicit LMS permissions, linked advocate, and location scope. Smart Search must verify that trust boundary, enforce permission and location checks server-side, and never accept these claims from ordinary client form fields.

Full-record field visibility remains a separate explicit grant matrix, not a synonym for broad case/location access. The same policy must govern display, detail, filter, sort, and export. A hidden field must not be inferable through filter results. Sensitive values and identifiers must never enter LLM prompts. Until the trusted principal contract and approved field matrix exist, expanded visibility remains denied.

The LMS aggregate audit is complete and should not be repeated without a specific discrepancy. Tasks 1, 6, and 7 remain open for the BSS integration contract, role/position × field matrix, location-scope verification, spoofing/hidden-field negative tests, and end-to-end acceptance. Continue the remaining repository-owned search/report functionality in parallel; do not block unrelated work on unavailable BSS source.


### Office-wise Directions Awaited fail-closed correction — 2026-12-30

- The Office-wise query previously encoded unverified assumptions for `DirectionCases.Status = 1`, the `ComplianceStatus = 'COMPLIED'` label, and `ActionByOfficeId -> OfficeAddressId`. Those assumptions are not supported by the current source evidence.
- Removed that speculative aggregate from the report query. `Directions Awaited` is now returned as NULL/unknown, not a misleading numeric zero, until the original LMS direction status and office relationship are verified. The query no longer touches DirectionCases for this metric.
- Regression tests assert the SQL omits DirectionCases and preserves NULL through output normalization.
- CI run 352, commit `b8e899b4f554fd8faa7d687386efefe961679c17`: Ruff passed; **406 tests passed, 18 subtests passed**.
- This is a fail-closed correctness improvement, not completion of Directions Awaited. Oracle source/relationship evidence is still required before implementing its count.

### Unattended Cases predicate checkpoint — 2026-12-30

- The Unattended Cases screen now enforces the Developer Guide's Live eligibility: `CaseStatusId NOT IN (10, 11, 14, 18)` and `AdvocateId IS NOT NULL`.
- The Oracle latest-proceeding path now ranks only rows with `CaseProceeding.HearingDateStatus = 1` for this report. It uses a LEFT OUTER JOIN and includes cases with no marked current proceeding, a NULL hearing date, or a hearing date older than three days (`DateOfHearing < SYSDATE - 3`). Other reports retain their existing latest-proceeding behavior.
- Regression coverage checks the five eligibility filters and compiled Oracle SQL shape, including the marker filter, outer join, missing-date cases, and three-day cutoff.
- CI run 345, commit `d864aebb0a99e16b911557f438fbd379d7667f6d`: Ruff passed; **406 tests passed, 18 subtests passed**.
- Remaining: compare this Developer Guide implementation with the original BSS report query and live Oracle totals; validate marker uniqueness/authority, exact date boundary, office/party-office fields, and proceeding amount aggregation. This does not close full report parity.

### Decided Cases predicate checkpoint — 2026-12-30

- The Decided Cases report now applies the server-authored status predicate `Cases.CaseStatusId IN (10, 11, 18)`, matching the Developer Guide's terminal decision states and excluding returned status 14. It does not trust LLM-generated status text for this report rule.
- Regression coverage verifies the exact status filter and preserves the captured 31 data columns.
- CI run 339, commit `82267a76e87e93a0400172c21a544b653653442d`: Ruff passed; **405 tests passed, 18 subtests passed**.
- Remaining: original UI Decision Status selector mapping (All Decisions / Decision Against / Decision In Favour), canonical decided-date source, fee calculations, office filter relationship, next-hearing selection, and read-only Oracle parity. This is a predicate implementation milestone, not full report acceptance.

### Latest CI checkpoint — 2026-12-30

- Commit `aac06deac532b0eb9288dbec1d731e7c8fb98385`, workflow run 334: Ruff passed; pytest passed (**405 passed, 18 subtests passed**).
- The Office-wise Unattended predicate now includes pending cases with no row marked `CaseProceeding.HearingDateStatus = 1`, as well as cases whose marked current proceeding has a missing or more-than-three-days-old hearing date. Regression tests cover both the missing-current-marker and marked-current-row conditions.
- This closes the identified SQL predicate regression only. It does **not** close Office-wise report parity: the original LMS totals, the current-proceeding marker's uniqueness/semantics, linked-office mapping, and Directions Awaited status/source still require read-only Oracle/UI evidence.
- Do not treat CI success as Oracle acceptance or production readiness. BSS session integration and role/position field grants remain external release gates.


### Office-wise Initiated classification correction — 2026-12-30

- The Office-wise report's Initiated predicate previously counted every non-terminal/non-returned case with no assigned advocate. That was broader than the Developer Guide's Initiated Cases rule.
- Updated Initiated to require `Cases.CaseStatusId = 12` and `Cases.AdvocateId IS NULL`. The office sample previously reconciled for OfficeCode 11561 had 9 status-12 cases and 9 Initiated, consistent with this rule.
- Added a regression test asserting both conditions. CI run 358 at commit `36c2e50d05ddf3841e1f16e3bc66dd52399429fe`: Ruff passed; **407 tests passed, 18 subtests passed**.
- This corrects the Initiated predicate against the Developer Guide and the available sample. It does not close original Office-wise report parity; Pending, office Basis/level, Unattended totals, Directions Awaited, exports, and live Oracle reconciliation remain open.


### Current-proceeding report adapter regression checkpoint — 2026-12-30

- CI run 365 at commit `7e24ad5488fa143ca648dd73a76a3f6ec6863443` passed Ruff and the full test suite after correcting the regression assertion to compile Oracle SQL with literal binds before checking the `HearingDateStatus = 1` marker (**408 passed, 18 subtests passed**).
- The adapter's current-proceeding report allowlist currently contains Case Details, Archived Cases, Pending Cases, Unattended Cases, Initiated Cases, Decided Cases, Cases by Reference, and Cases up to 1 Lac. These report paths use a LEFT OUTER join to preserve cases with no marked current proceeding; Unattended additionally applies the missing/undated/or-more-than-three-days-old hearing predicate. Generic historical proceeding searches remain on their historical path.
- This is CI-verified adapter behavior, not live Oracle acceptance. Still required: verify the exact runtime report titles for every allowlist entry, that `HearingDateStatus=1` is unique/authoritative per case, the original report's no-current-row behavior, exact date boundaries, and live result/count parity. Do not treat CI as proof of those source semantics.


## 2026-12-30 — Cases by Reference current-proceeding routing

- Traced the execution path: `execute_search_plan()` copies each `ResultTablePlan.title` directly into `OracleQuery.title`; the adapter's current-proceeding report allowlist is therefore driven by the server-authored screen title, not the original free-form query.
- Found and fixed a concrete routing gap: `_apply_oracle_cases_by_reference_screen()` previously replaced the grid columns but retained the planner's default title, so the adapter's existing `cases by reference` current-proceeding allowlist entry was not activated for that report. The projection now assigns the deterministic title `Cases by Reference`.
- Added a regression assertion for the screen title. CI workflow #368 passed: Ruff clean; 408 tests passed; 18 subtests passed.
- Added an adapter-level SQL assertion proving that the resulting `Cases by Reference` title activates the `HearingDateStatus = 1` ranked-proceeding path. CI workflow #370 passed: Ruff clean; 408 tests passed; 18 subtests passed.
- This closes only the title-to-adapter routing gap. Live Oracle marker uniqueness, multiple marked-row semantics, no-current-row behavior, hearing-date boundaries, and original LMS result/count parity remain open evidence gates. No live Oracle data was queried or changed.


## 2026-12-30 — Current-proceeding marker integrity audit added

- Extended `scripts/validate_oracle_case_proceedings.py` with aggregate-only checks for `HearingDateStatus`: NULL/zero/one/other distributions, marked-row references with NULL or orphan CaseId, number of cases with/without a marked row, and per-case duplicate marker groups/excess rows.
- The audit requires the marker column to exist, fails on orphan marked rows or more than one marked row per case, and deliberately does not require every case to have a marked row (the report adapter uses a LEFT OUTER join). It does not expose case identifiers, case numbers, or proceeding business values and does not enable a registry relationship.
- CI workflow #372 passed: Ruff clean; **408 tests passed, 18 subtests passed**.
- Still required: run this script against the configured read-only LMS Oracle connection and inspect the aggregate output. CI validates code quality only; marker authority, original UI no-marker behavior, date boundaries, and report count parity remain unverified until Oracle/UI evidence is available.


### Current-proceeding report-title contract tests — 2026-12-30

- Added explicit screen-title assertions for all eight Case Management projections that must use current proceedings: Case Details, Archived Cases, Pending Cases, Unattended Cases, Initiated Cases, Decided Cases, Cases by Reference, and Cases up to 1 Lac.
- Added adapter-level regression coverage that compiles the SQL for all eight exact titles and verifies the `HearingDateStatus = 1` filter, ranked current-proceeding source, and LEFT OUTER join are activated for each.
- CI workflow #375 passed: Ruff clean; **409 tests passed, 18 subtests passed**.
- This closes the code-level title/allowlist mismatch risk for these projections. It does not validate live marker integrity or source report semantics; run the aggregate Oracle audit before claiming report parity.


### Marker audit null-reference fail-closed correction — 2026-12-30

- Tightened the read-only current-proceeding audit: a row marked `HearingDateStatus = 1` with a NULL `CaseId` now fails validation, just like an orphan reference or multiple marked rows for one case. Previously it was counted and reported but not included in the fail-closed integrity condition.
- CI workflow #377 passed: Ruff clean; **409 tests passed, 18 subtests passed**.


### Live Oracle CaseProceeding integrity validation — 2026-12-30

- The user executed `scripts/validate_oracle_case_proceedings.py` against the configured read-only LMS Oracle connection. The aggregate-only validation completed successfully; no business values were selected or displayed and no writes were attempted.
- Parent/child integrity: 51,066 Cases; 155,976 CaseProceeding rows; zero NULL CaseId values on either side; zero NULL or duplicate CaseProceedingId values; all 155,976 proceeding references matched an existing case; zero orphan references; INNER JOIN returned exactly 155,976 rows. All 51,066 cases have at least one proceeding.
- Current marker distribution: 51,065 rows have `HearingDateStatus = 1`; 104,911 have `= 0`; no NULL or other marker values. All 51,065 marked rows match an existing case. There are no cases with multiple marked rows. Exactly one case has no marked current proceeding.
- Result: live Oracle key integrity, one-to-many cardinality, and marker uniqueness/reference checks pass. The one unmarked case is valid under the existing LEFT OUTER JOIN design and must remain represented with NULL current-proceeding fields.
- This closes the live integrity measurement for the Cases–CaseProceeding relationship and marker uniqueness. It does **not** independently prove that `HearingDateStatus = 1` is the original LMS's authoritative current-proceeding business definition, nor does it prove each report's no-marker behavior, date boundaries, or report totals. Those original-source/UI parity gates remain open.

### Server-owned Case report filter precedence — 2026-12-30

- Found a report-integrity gap: fixed report predicates were appended to planner filters, but contradictory planner conditions could remain in either the ANDed `filters` or ORed `any_of` group. Those conditions could silently narrow or distort a server-defined report.
- Added one shared override helper that removes planner conditions only for fields governed by the report's server-authored rules, then installs the authoritative conditions. Unrelated user-specified filters remain intact.
- Applied consistently to Pending, Archived, Initiated, Unattended, Decided, and Cases up to 1 Lac. The existing disputed-amount boundary for Cases up to 1 Lac remains a candidate pending original report-SQL parity; this change does not validate that business formula.
- Added six focused regression tests covering contradictory AND/OR conditions and preservation of unrelated filters across all six reports.
- GitHub Actions workflow run 390 at commit `5cbdda28fddd0a40f6073e1ebb94486fec87e315`: Ruff passed; **416 tests passed, 18 subtests passed**.
- This closes the planner-versus-server filter precedence defect at code level. Original CaseRules/controller parity, exact report dates/formulas, and live Oracle report totals remain separate acceptance gates.

### Office-wise unverified Basis fail-closed correction — 2026-12-30

- The Office-wise query previously hardcoded `Basis = 'Area'` even though the original report's Basis options and calculation semantics have not been verified.
- Changed Basis to an explicit NULL until authenticated UI option values and the original report's Basis behavior are captured. Output normalization preserves the unknown value instead of presenting a guessed label.
- Extended SQL compilation and normalization regression tests to assert `NULL AS BASIS` and preserve NULL in the returned row.
- GitHub Actions workflow run 392 at commit `33c1639390abf1dd07b34a17f95093e31ac9b58f`: Ruff passed; **416 tests passed, 18 subtests passed**.
- This is a fail-closed accuracy correction only. Office-wise Basis options/semantics, subdivision-to-office mapping, Pending/Unattended parity, Directions Awaited, export parity, and live Oracle totals remain open.

### Report projection completeness fail-closed guard — 2026-12-30

- The shared `_apply_oracle_case_report_screen()` helper previously skipped requested screen fields when their logical field was absent from the registry or not marked displayable. This could silently produce an incomplete report grid.
- The helper now rejects the projection and names the unavailable logical fields. A report must map every captured UI column to an approved display field or an explicit virtual placeholder; missing columns are not silently dropped.
- Added a regression test proving an unmapped requested UI field raises a clear error rather than disappearing from the report.
- GitHub Actions workflow run 395 at commit `13687b0f721679161533c9e284104a6e33d47e61`: Ruff passed; **417 tests passed, 18 subtests passed**.
- This is a code-level completeness safeguard. It does not certify the underlying report field mappings, source formulas, role-based exposure, or original LMS/Oracle parity; those remain separate acceptance gates.

### Advocate report projection consistency — 2026-12-30

- Reused the strict report-projection helper for Advocate Fees & Advances and Advocate Efficiency. These projections previously filtered their requested columns silently when a field was missing or not approved for display; they now fail closed using the same explicit missing-field check as case-based reports.
- Existing regression coverage confirms all six Advocate Fees & Advances columns and all fifteen Advocate Efficiency columns remain present.
- GitHub Actions workflow run 398 at commit `6c3e7f0af55b6c443886f7918a364784c8325da4`: Ruff passed; **417 tests passed, 18 subtests passed**.
- The helper now prevents silent column loss across case-based and these Advocate reports. Original LMS source parity, authorization-based sensitive display, derived-value formulas, and export reconciliation remain open.

### Strict projections extended to additional LMS directories and reports — 2026-12-30

- Extended the shared fail-closed report projection helper to Add Court, Direction Cases, Party Offices, and Cases by Reference. These screens previously silently skipped missing or non-displayable requested columns.
- Each captured field is now required to exist in the approved registry and be explicitly displayable (including an approved virtual NULL placeholder where the source is unresolved); otherwise projection fails with the exact unavailable field names. This prevents a partial grid from masquerading as a complete original-LMS result.
- GitHub Actions workflow run 400 at commit `b9684ccf3104451c0e2d480f54d6d864b0901dc4`: Ruff passed; **417 tests passed, 18 subtests passed**.
- The first Cases by Reference CI attempt exposed one obsolete import; it was removed. GitHub Actions workflow run 402 at commit `09c0db9defaf570274d824c2fd83f637f0ae0edd`: Ruff passed; **417 tests passed, 18 subtests passed**.
- This is a projection-completeness control, not proof that unresolved lookup relationships, source formulas, filters, exports, or original report totals are reconciled. Those remain open acceptance gates.

### Strict report projections extended to core Case and operational reports — 2026-12-30

- Reconcile Cases now uses the shared strict projection helper. Its 13 captured data columns must all be registered and displayable, including explicit virtual placeholders for unresolved CIBS-derived values; silently omitted fields are rejected.
- Extended the same completeness check to Unattended Cases, Initiated Cases, Decided Cases, Daily Diary, Court Clerk Report, Court Clerk Info, and Color Wise Cases. Existing server-owned report predicates and their unrelated filters are preserved.
- The shared helper validates every requested logical field and requires explicit displayability; it does not create guessed joins or populate unverified values.
- GitHub Actions workflow run 402 at commit `09c0db9defaf570274d824c2fd83f637f0ae0edd`: Ruff passed; **417 tests passed, 18 subtests passed**.
- The first core-report refactor run identified obsolete local imports; those were removed. GitHub Actions workflow run 407 at commit `8f1ec651eb5b6bd59353a05815039d70b199fbe4`: Ruff passed; **417 tests passed, 18 subtests passed**.
- This closes silent-column-drop paths in these report projections only. It does not verify the original report formulas, linked-office/lookup semantics, exports, role-specific field access, or live Oracle totals.

### Case Details projection now validates all original grid fields — 2026-12-30

- The 35-column Case Details screen now routes through the shared strict projection helper rather than constructing unchecked field references directly. Every captured field must be registered and explicitly displayable before the query plan is accepted.
- Existing Case Details regression coverage confirms the full 35-column order and preservation of the user's filter.
- GitHub Actions workflow run 409 at commit `da32c0260fbcc802e7dacc3aad8becf9f2740be3`: Ruff passed; **417 tests passed, 18 subtests passed**.
- This adds a validation gate for Case Details projection completeness; it does not close original controller parity, role-based field exposure, or Oracle result/export reconciliation.

### Report projection requires the correct base result entity — 2026-12-30

- Hardened the shared report projection helper to reject plans that do not contain the report's required base entity. Previously, a valid field list could be accepted while no matching result table was actually updated.
- Added a regression test proving a Case report cannot silently pass through an Advocate-only result plan. Missing fields and missing base result tables now both fail closed.
- GitHub Actions workflow run 409 at commit `da32c0260fbcc802e7dacc3aad8becf9f2740be3`: Ruff passed; **417 tests passed, 18 subtests passed**.
- GitHub Actions workflow run 412 at commit `e542760451095a57ec98e9f68fde3195e2c92ea2`: Ruff passed; **418 tests passed, 18 subtests passed**.
- This strengthens plan validation, not source/business-rule parity or production authorization.

### Stay Orders > 6 Months report safety boundary — 2026-12-30

- Added a deterministic Oracle preflight for explicit six-month Stay Orders report requests. Until the original report's exact threshold boundary and derived columns (Age of Stay/Age of Case, recoverable/deferred amounts, next hearing, tariff) are reconciled, the request returns a clarification instead of allowing the LLM to invent a date filter or execute a generic partial case search.
- Ordinary Stay Order date searches are not blocked by this report-specific guard. Regression tests also assert that the blocked report request never reaches the LLM or database.
- GitHub Actions workflow run 414 at commit `51cbfc8b140b3a0e9f51fbc24c8f1beaaa0f5c0a`: Ruff passed; **421 tests passed, 18 subtests passed**.
- The report remains intentionally unimplemented pending authoritative report SQL/verified sample parity. This guard prevents misleading output; it is not report completion.

### P0 report ambiguity guards — 2026-12-30

- Added a deterministic preflight for explicit `Newly Initiated` report requests. Its captured Institution/Entry/Next Hearing date ranges, Advocate and Include All Stages controls are known, but date basis, default stage/status inclusion, counsel-engagement semantics and next-hearing selection remain unverified. The guard prevents silently equating it with the separate status-12 Initiated Cases report.
- Added regression coverage proving ordinary `Initiated Cases` requests remain unaffected and an explicit Newly Initiated report never reaches the LLM or database while source semantics are unresolved.
- GitHub Actions workflow run 414 at commit `51cbfc8b140b3a0e9f51fbc24c8f1beaaa0f5c0a`: Ruff passed; **421 tests passed, 18 subtests passed** (Stay Orders guard).
- GitHub Actions workflow run 418 at commit `7ab36ddedb111871206b85ce06f2a44aa6020aa5`: Ruff passed; **424 tests passed, 18 subtests passed** (Newly Initiated guard).
- Both reports remain open for source SQL and representative original-LMS parity; the preflights prevent guessed execution and are not substitutes for implementation.

### Cases up to 1 Lac summary route safety boundary — 2026-12-30

- Added a deterministic preflight for explicit summary/aggregate/breakdown requests for Cases up to 1 Lac. The original `/upto-1lac` summary route contains three aggregate tables, while the current implementation only covers a detail-grid route; the detail grid is no longer allowed to masquerade as the requested summary.
- Ordinary Cases up to 1 Lac detail requests remain eligible for the existing detail flow. Regression tests verify both the distinction and that summary requests do not reach the LLM or database.
- The first CI attempt exposed only a wording mismatch in the assertion; the test was aligned with the Roman Urdu clarification text.
- GitHub Actions workflow run 422 at commit `1523db66babf0465453a6e9756097a7c9f468588`: Ruff passed; **427 tests passed, 18 subtests passed**.
- The three aggregate queries/formulas and live sample totals remain unimplemented pending original report SQL and reconciliation.

### Assistant Work / Performance report safety boundary — 2026-12-30

- Added a deterministic preflight for Assistant Work/Performance Report requests. The Assistant and Date From/To controls are captured, but the assistant identity source, date basis, three output columns, and performance aggregation formula are not verified. The request now clarifies rather than guessing whether the assistant is an LMS user, clerk, or another entity.
- Ordinary case searches mentioning an assistant remain unaffected. Regression tests assert the unverified report never reaches the LLM or database.
- GitHub Actions workflow run 425 at commit `e82672cce5a91fa3f78cd3878aee0c156c92e05c`: Ruff passed; **430 tests passed, 18 subtests passed**.
- Assistant Work Report remains open pending original source query and sample-total reconciliation.

### Cases by Reference filter semantics guard — 2026-12-30

- Added preflight protection for the captured Civil & Criminal Cases by Reference report when users request a single Civil/Criminal classification, Entry Date range, or Next Hearing date range. Those code mappings, date basis/boundaries, and report-specific proceeding selection remain unverified; the request now clarifies rather than guessing.
- The default combined Civil and Criminal report remains available, and ordinary unfiltered Cases by Reference requests are not blocked. Regression tests also verify blocked filters never reach the LLM or database.
- An initial matcher treated the report's default combined Civil-and-Criminal wording as a single-class filter; the matcher was narrowed to actual single-class intent and the regression test now covers both paths.
- GitHub Actions workflow run 430 at commit `0e005bc35f28319371ab41a11aaba57e300fa8fe`: Ruff passed; **433 tests passed, 18 subtests passed**.
- This guard does not close the remaining report filters, source formulas, export parity, or Oracle sample reconciliation.


### Reconcile Cases source-row identity contract — 2026-12-30

- Tightened the paginated CIBS response validator to require the source `customer_id` alongside the captured report fields. The Oracle aggregate already selects `CUST_ID`; validating its presence prevents a malformed upstream row from being accepted as complete.
- Added a regression test proving the validator rejects a row missing `customer_id`. The customer ID remains an internal source identity and is not added to the original 13-column Reconcile Cases grid.
- GitHub Actions workflow run 434 at commit `5f9b6e7888ae540a07e1f76698c13f6bcdf5c350`: Ruff passed; **434 tests passed, 18 subtests passed**.
- This closes only the source-row shape check. It does not reconcile CIBS aggregation with the original BSS endpoint, prove page totals/counts, approve customer address display, or establish production BSS authorization and export parity.


### Reconcile Cases pagination offset correction — 2026-12-30

- Fixed the dedicated CIBS report executor to bind `OracleQuery.offset` instead of hardcoding zero. Previously, requests for later pages silently repeated the first page even though the shared Oracle query contract carried an offset.
- Added a regression test asserting that a page-two request (offset 25, limit 25) reaches the SQL execution parameters unchanged.
- GitHub Actions workflow run 437 at commit `198bf557e976a8df72bf89a85a2ea318c181dc52`: Ruff passed; **435 tests passed, 18 subtests passed**.
- This fixes page selection in the executor; it does not establish total-count/page-count reporting, BSS API parity, or production UI pagination integration.


### Reconcile Cases typed multi-value filters — 2026-12-30

- Hardened the dedicated CIBS filter builder's `in` operator. Date lists are now parsed as strict ISO dates, numeric lists are bound as finite `Decimal` values, and text lists reject non-string values. This avoids Oracle NLS-dependent implicit date conversion and inconsistent numeric binding.
- Added positive coverage for date and decimal lists plus negative tests for malformed dates, non-finite numbers and non-text values.
- GitHub Actions workflow run 442 at commit `ef7a9ab78fb1468eba0f791f9520f9581e123067`: Ruff passed; **439 tests passed, 18 subtests passed**.
- The earlier pagination correction remains verified by workflow run 437. CIBS source totals, full BSS parity, exact original filter controls and export reconciliation remain open.


### Reconcile Cases scalar filter type safety — 2026-12-30

- Extended the CIBS filter builder's strict value checks from `in` lists to scalar comparisons: dates must be exact ISO `YYYY-MM-DD` strings, numeric values must parse to finite `Decimal`, and text comparisons must receive strings.
- Added regression coverage for valid typed date/number comparisons and invalid date, non-finite numeric, and non-text scalar inputs.
- GitHub Actions workflow run 445 at commit `48bb252e79e559bdb85af44b2918773735031b5b`: Ruff passed; **443 tests passed, 18 subtests passed**.
- This completes consistent scalar/list bind validation for the currently mapped CIBS filter fields. It does not prove the original BSS endpoint's report totals, predicates, dropdowns, export, or live Oracle data parity.


### Oracle validation environment clarification — 2026-12-30

- The configured **LMS-Test-DB** is the required Oracle integration and report-reconciliation target for development acceptance. Production/live Oracle access is not a prerequisite.
- Keep acceptance evidence separated: CI unit/regression tests; LMS-Test-DB Oracle execution, schema, row-count and report-parity checks; production rollout checks only when deployment is authorized.
- Do not describe missing production access as a blocker to completing test-environment validation.


### Server-side result-table offset propagation — 2026-12-30

- Added a per-result-table offset argument to the data-access contract without exposing pagination controls to the LLM-generated search-plan schema.
- Propagated validated offsets through both Oracle and the isolated SQLAlchemy test adapter. Oracle directory batch retrieval now starts from the requested offset, and the dedicated Reconcile Cases query receives the same offset.
- Added tests for SQLAlchemy page selection, Oracle plan offset propagation, directory continuation from a nonzero offset, and rejection of negative, boolean, out-of-range, or invalid table-index offsets.
- GitHub Actions workflow run 463 at commit `cefe7749bade21eed58ae51e19879740311cf077`: Ruff passed; **449 tests passed, 18 subtests passed**.
- This closes backend offset propagation. The Streamlit results UI still paginates within the rows already loaded; interactive page-triggered database fetches and end-to-end LMS-Test-DB page navigation remain to be implemented/verified.


### On-demand result pagination in the Streamlit UI — 2026-12-30

- Added server-side page retrieval for an individual result table. The UI retains the validated search plan in session memory and requests the next Oracle/SQLAlchemy page only when the user reaches the end of currently loaded rows; unrelated result tables are not re-executed for that page request.
- Page requests use the existing validated query plan and bound Oracle offset path. No pagination values are supplied to the LLM.
- UI counts now describe loaded rows, and CSV/TSV controls explicitly state that they export currently loaded rows. Full-result export parity remains an acceptance item; users can load further pages before exporting.
- GitHub Actions workflow run 471 at commit `9537aed1ed846bfef1c0c87437531d28e7cff9ec`: Ruff passed; **455 tests passed, 18 subtests passed**.
- Restored chats whose original validated plan is no longer in session memory retain client-side paging over their saved rows; a new query in the active session supports on-demand page fetching.
- LMS-Test-DB execution remains the Oracle integration target for verifying real result-page continuity and row ordering.


- Follow-up UI hardening persists page-fetch errors and end-of-results notices in the chat snapshot so feedback survives Streamlit reruns. Exports are explicitly labelled as loaded-row exports rather than implying a full-result download.
- GitHub Actions workflow run 473 at commit `a81fe6cbf5f2b5e1cf1a71ee7d7235b827db9dcc`: Ruff passed; **455 tests passed, 18 subtests passed**.


### Sensitive identifiers in OR filter conditions — 2026-12-30

- Closed an identifier-handling gap for plans that place a protected identifier inside the any_of (OR) filter group. The guard now scans both AND and OR conditions, and the legacy restore helper restores values in both groups.
- The production identifier enforcer already preserves OR semantics and routes placeholders to Python-approved fields; added regression coverage proving a masked phone token in an OR condition is routed to the verified advocate contact field without changing the other OR condition.
- GitHub Actions workflow run 478 at commit `f1daad3f12a276312bcf852229f50723073897c5`: Ruff passed; **457 tests passed, 18 subtests passed**.


### Reconcile Cases aggregate parity and filter bounds — 2026-12-30

- Added defensive limits inside the dedicated CIBS SQL builder: at most 100 values per `IN` predicate and at most 500 characters per text comparison, including `contains`/`starts_with`. This duplicates the public search-plan bounds at the SQL boundary so direct adapter callers cannot bypass them.
- Added an unpaged aggregate query derived from the same CIBS report CTE, row predicates and joins. The read-only Test-DB audit script now prints actual consumer count, deferred total and outstanding total beside the captured Reconcile Cases UI snapshot (1,735,204; 145,955,660,682.10; 6,381,501,612.71), with deltas and a parity result. It prints aggregate values only, not customer identifiers.
- Added SQL-construction and filter-bound regression tests. GitHub Actions workflow run 490 at commit `2db62593f6faf3d97b49105c2c8a896285c1b85c`: Ruff passed; **461 tests passed, 18 subtests passed**.
- The aggregate parity script is ready for execution against LMS-Test-DB; no Test-DB result is claimed until that Oracle query has actually run.

- Hardened the aggregate audit outcome: the read-only validator now exits nonzero when the exact LMS `Cases` object is unavailable or any of the three Reconcile Cases totals differs from the captured UI baseline, rather than merely printing a warning. GitHub Actions workflow run 493 at commit `a143adf5051a365b63f8737a3ab3429ab25115ea`: Ruff passed; **461 tests passed, 18 subtests passed**.


### Reconcile Cases captured-filter safety boundary — 2026-12-30

- Reconciled the captured UI controls against the current query: Circle, Division, Sub-Division, Reference No, aggregate amount filters and supported sorting have mapped paths; Party Office, source-row Deferred Date ranges, non-Court authority scope, and disabling the Still Deferred positive-balance scope do not yet have verified semantics.
- Added deterministic pre-LLM clarification guards for those unsupported control requests. They do not execute a guessed query or touch the database. Ordinary Reconcile Cases searches and verified geography/reference filters remain eligible.
- Corrected the report projection comment: the dedicated CIBS query supplies the captured 13 data columns; aggregate source semantics remain subject to the LMS-Test-DB comparison.
- GitHub Actions workflow run 497 at commit `43b34018e7c31d3ae2bc58368d65883a39d0fdf8`: Ruff passed; **464 tests passed, 22 subtests passed**.
- Test-DB parity is still pending execution of the read-only aggregate audit; the captured UI baseline is not treated as a confirmed match.


### Reconcile Cases filter-boundary and registry parity hardening — 2026-12-30

- Closed a second text-size bypass: text values inside `IN` lists now enforce the same 500-character maximum as scalar text and pattern filters. Added regression coverage.
- Added a registry-to-SQL parity test over every dedicated Reconcile Cases SQL filter/sort field, ensuring each is present in the Case registry and explicitly filterable/sortable. Added aggregate-query coverage confirming the same report dimension joins are retained and pagination is removed for whole-result totals.
- GitHub Actions workflow run 502 at commit `431a9803a759fd41ca9fac676cddb304af9ccdf1`: Ruff passed; **467 tests passed, 22 subtests passed**.
- The read-only aggregate comparison remains prepared for LMS-Test-DB; its output has not been supplied/executed in this development session, so report-total parity remains open.


### Consumer Profile primary-key evidence correction — 2026-12-30

- Reconciled the existing Consumer Profile mapping against the user's supplied LMS-Test-DB Oracle metadata export and constraint inventory. `TBL_CUSTOMERS.CUSTOMERID` is an enabled, validated PRIMARY KEY with a valid unique index; the prior `candidate_key_not_declared_primary_key` annotation was stale.
- Updated the Oracle entity manifest to `key_review="declared_primary_key"` and changed the regression test to assert the verified key status. The mapping already contains all 19 physical columns recorded for `TBL_CUSTOMERS`; this correction does not expand field exposure or add a customer join.
- Consumer search remains exact-identifier anchored (Reference No or Customer ID) to protect the multi-million-row source. The other five UI identity modes, additional customer/billing report sources, data-owner/privacy approval, and field-level role permissions remain open; no unsupported lookup or join was enabled.
- GitHub Actions workflow run 52726775639 at commit `c2bd04da7acdbb3f9824769047042d0ee17e604e`: Ruff passed; **467 tests passed, 22 subtests passed**. The first run exposed two stale key-status assertions in registry tests; both were corrected and the final run is green.


### Billing relationship audit completeness correction — 2026-12-30

- Fixed a metadata-validation defect in `scripts/validate_oracle_billing_relationships.py`: a dictionary comprehension overwrote earlier candidate columns when multiple key candidates belonged to the same Oracle table. The audit now accumulates every required column per table before checking the LMS-Test-DB schema.
- Extracted the required-column inventory into a pure helper and added regression coverage for multi-column tables (`query_file_information`, `Cases`) and the CIBS/customer source candidates.
- This makes the read-only audit fail closed when any candidate column is missing; it does not approve a relationship or enable a search module. LMS-Test-DB execution and semantic/UI mapping approval remain outstanding.


### Billing relationship candidate-key NULL evidence — 2026-12-30

- Extended the read-only billing/customer/CIBS relationship audit to report NULL candidate-key rows alongside duplicate-key groups and duplicate excess. A column with no duplicates is not sufficient evidence of a usable key if it contains NULLs.
- Applied the same NULL/duplicate evidence to referenced target columns, and added an isolated in-memory SQL regression test for a candidate key containing both a NULL and a duplicate.
- This remains metadata/cardinality evidence only. No relationship or Smart Search field is approved by this audit; LMS-Test-DB execution and original UI semantic reconciliation remain required.


### Billing relationship source-side NULL coverage — 2026-12-30

- Extended each candidate-reference audit to count NULL source keys explicitly, in addition to non-NULL, matched and unmatched source rows and target-side NULL/duplicate metrics.
- Added an in-memory regression test covering a NULL source key, an unmatched key, a duplicate target key and a NULL target key. Corrected the candidate-key report heading to reflect the three reported metrics.
- This is still a read-only structural audit, not relationship approval. LMS-Test-DB execution and original UI/source-semantic reconciliation remain open.


### Consumer/CIBS relationship audit cardinality correction — 2026-12-30

- Corrected scripts/validate_oracle_consumer_cibs.py: its prior inner-join count could multiply matched source rows when a candidate target key had duplicates, overstating matches and understating unmatched rows.
- Relationship coverage now uses an existence check, counts source-side NULLs explicitly, and reports target-side NULL and duplicate-key metrics. This keeps each source row counted at most once while preserving evidence of target cardinality defects.
- Added isolated in-memory regression coverage for duplicate target keys, unmatched source keys and NULLs on both sides.
- No customer/CIBS join or searchable mapping is enabled by this audit. LMS-Test-DB execution and business-semantic/UI approval remain outstanding.


### Reconcile Cases response-field contract — 2026-12-30

- Tightened the CIBS Reconcile Cases page validator to require the address key as part of every returned row. The query already selects the address, and the user-defined result contract includes it; previously a malformed/incomplete row could pass validation without it.
- Added a regression test proving that omission of the address field is rejected while NULL address values remain valid (presence is required; data itself may be NULL).
- This validates response shape only; it does not claim address source completeness or authorize any new customer joins.


### Reconcile Cases last-deferment dimension consistency — 2026-12-30

- Corrected the grouped CIBS row so its displayed/reference-filter and subdivision dimensions are selected from the same maximum DOC_ID rank already used to identify the last authority/RO record. Plain MAX(REFERENCE_NO) and MAX(SUBDIV_CODE) could independently select values from unrelated deferment rows for the same customer.
- Used Oracle KEEP (DENSE_RANK LAST ORDER BY DOC_ID) aggregates and added SQL regression assertions. No new join, source field, or report predicate was introduced.
- This aligns dimensions with the existing last-document selection; it does not independently prove that DOC_ID is the original LMS definition of “latest”, resolve duplicate DOC_ID ties, or close the LMS-Test-DB aggregate parity gate.


### Reconcile Cases page row-identity and page-size integrity — 2026-12-30

- Hardened the dedicated CIBS response validator to reject rows with a NULL/blank customer identity, duplicate customer identities within a page, and responses exceeding the requested page size.
- Added regression coverage for each invariant. These checks detect join fan-out or malformed upstream pagination before duplicated customer records can be presented as valid report rows.
- This is a response-integrity guard only: cross-page uniqueness, source join cardinality and aggregate totals still require LMS-Test-DB execution and comparison with the original report.


### Reconcile Cases lookup-join cardinality protection — 2026-12-30

- Replaced four direct descriptive lookup joins (authority/subtype, RO user, subdivision hierarchy, customer profile) with one-row-only lookup CTEs. Each CTE groups by its candidate lookup key and admits a key only when exactly one source row exists (`HAVING COUNT(*) = 1`).
- This prevents duplicate lookup keys from multiplying one grouped CIBS customer into multiple result rows and inflating the aggregate count/sums. Ambiguous lookup labels become NULL rather than selecting an arbitrary source value; the underlying customer/deferment aggregates are preserved.
- Added SQL regression coverage for all four uniqueness gates and the replacement joins. This is a fail-closed cardinality safeguard, not proof that the candidate lookup keys are semantically approved or that LMS-Test-DB totals match the original report.


### Office-wise audit status-classification safety — 2026-12-30

- Removed hardcoded `PENDING_STATUS_IDS=(2, 13)` and sample-derived status labels from the read-only Office-wise semantics audit. The audit now reports raw status IDs (and the actual `CaseStatus` lookup label when that lookup is available) plus reminder presence by status; it no longer labels cases Pending or computes a reminder subset from an unverified status list.
- Added a regression guard against reintroducing the hardcoded classification. This corrects audit evidence quality only; Office-wise report predicates and original-controller parity remain unverified.


### Office-wise current-proceeding audit alignment — 2026-12-30

- Corrected the read-only Office-wise semantics audit to identify the current hearing using the LMS `HearingDateStatus=1` marker, rather than taking `MAX(CaseProceedingId)` across all historical proceedings.
- The audit now reports marked-current cases, cases with multiple marked rows, Area cases without a marked current row, and missing/stale/recent dates on the marked row. It no longer applies the unverified Pending classification to these proceeding metrics.
- Added regression coverage to prevent reintroducing latest-history selection or the unverified Pending subset.
- This aligns audit evidence with the known LMS current-proceeding marker; Office-wise report/controller parity and LMS-Test-DB execution remain outstanding.


### Office-wise office-code cardinality audit — 2026-12-30

- Extended the read-only semantics audit to measure `OfficeAddress.OfficeCode` nulls, duplicate groups/excess rows, and coverage against `Cases.SubdivisionCode` in both directions.
- This directly checks the join key used by Office-wise aggregation: duplicate address rows can duplicate office output rows, while unmatched subdivision codes can omit case populations from office results.
- Added regression coverage for the new audit outputs.
- No uniqueness or relationship assumption is promoted to production from this metadata audit. LMS-Test-DB results and original report reconciliation are still required.


## Office-wise audit regression checkpoint — 2026-12-31

- The read-only Office-wise semantic audit now checks `OfficeAddress.OfficeCode` NULLs, duplicate groups/excess rows, unmatched non-null `Cases.SubdivisionCode` values, and office codes with no matching cases before any production report join is considered.
- The audit's `Cases` and `OfficeAddress` metadata references are initialized before the cardinality checks. A regression test protects this ordering so a future refactor cannot reintroduce the CI failure.
- The current-proceeding audit uses `CaseProceeding.HearingDateStatus = 1` and reports duplicate marked-current rows rather than treating the latest historical proceeding as current.
- CI at commit `206949e862f470da9a043b3587ef80b36addb354`: Ruff passed; **481 passed, 22 subtests passed**.
- These checks validate audit code and regression behavior only. Office-code cardinality/coverage, report totals, original status predicates, Basis, Linked-office behavior, Unattended logic, Directions Awaited, and export parity still require authorized LMS-Test-DB evidence and original LMS comparison. No new report join or metric is approved by this checkpoint.


### Planner related-field visibility coverage — 2026-12-31

- Expanded Oracle planner capability metadata to list display-only fields on approved related entities. Previously the planner received related fields only when filterable or sortable, even though the application could safely project some additional displayable related fields after plan validation.
- Kept the distinction explicit: requested-entity filterable fields retain their labels and types; related-entity filter/sort metadata remains unchanged; display-only related fields are listed separately and are not presented as filterable or sortable.
- Added regression coverage that compares the planner metadata against the registry's display-only related fields. Compact identifier-only representation avoids adding labels that are unnecessary for field selection.
- The prompt-size regression ceiling is now 20,000 characters to account for the complete approved related-field inventory. This is a character-size guard, not a provider token-budget guarantee; runtime provider token usage and Groq limits remain separate operational constraints.
- GitHub Actions run `52906510407` at commit `1d63bf332f063209f7f9bb75e1af6ad132a08bbd` passed: Ruff clean; **484 tests passed, 22 subtests passed**. This closes the planner metadata regression gate only. No new Oracle fields, relationships, or permission grants were introduced.



### Reconcile Cases result-projection integrity — 2026-12-31

- The dedicated CIBS route now projects only the requested Reconcile Cases grid fields, preserving request order and original LMS headings instead of unconditionally returning all 13 columns.
- The Oracle adapter independently rejects unsupported result columns for this dedicated route. This prevents a request for an unrelated Cases field from silently receiving a fixed CIBS report result under a misleading heading.
- Added regression coverage for selective projection, source-field mapping, original headings, and rejection of unrelated columns. Existing route-validation tests now use captured Reconcile Cases columns.
- GitHub Actions run `52914702145` at commit `5ca4a96eb96ec402630ba349689b873c6dbee8c8` passed: Ruff clean; **507 tests passed, 22 subtests passed**.
- This closes a result-shape integrity defect in the dedicated adapter route. It does not establish CIBS aggregate parity, source-key semantics, or total reconciliation; those still require authorized LMS-Test-DB comparison.



### Oracle numeric-filter finite-value guard — 2026-12-31

- The Oracle adapter now rejects NaN and positive/negative infinity for numeric filter values, including members of `in` lists. This is enforced independently at the data-access boundary, not only by the planner.
- Added regression cases for non-finite float and Decimal values. Ordinary finite numeric filters and existing query bounds are unchanged.
- GitHub Actions run `52914844565` at commit `95af6498f1aacd75413bacc95f8cb65c576a8e01` passed: Ruff clean; **511 tests passed, 22 subtests passed**.
- This is input-integrity hardening; it does not change field eligibility or establish live Oracle/report parity.



### Oracle canonical date-filter validation — 2026-12-31

- The Oracle adapter now requires string date filters to round-trip exactly as `YYYY-MM-DD`; alternate ISO forms accepted by Python's permissive parser (such as compact or week-date forms) are rejected at the data-access boundary.
- Added regression cases for non-canonical date strings. Existing date/datetime objects and canonical date strings remain supported.
- GitHub Actions run `52915069724` at commit `993c44f0a50a9a7423d9965a416c170e9ffe210e` passed: Ruff clean; **514 tests passed, 22 subtests passed**.
- This closes input-format consistency at the Oracle adapter boundary; it does not establish live Oracle result parity.



### Remove persistent local chat/audit databases — 2026-12-31

- Replaced the UI's on-disk SQLite chat and query-audit databases with a thread-safe, bounded process-memory store. No local SQLite files are created for chat history or audit records.
- Chat history remains available across Streamlit reruns, is scoped by username/session ID, refreshes its two-hour inactivity expiry on load/save, and is cleared on process restart. The cache is capped at 200 sessions and 8 MiB per transcript.
- Query audit remains identifier-masked and is capped at 2,000 recent entries in process memory. The UI now accurately states that it is ephemeral rather than a permanent audit log.
- Added regression tests for two-hour expiry/refresh, owner isolation, delete behavior, identifier masking, bounded audit retention, and no SQLite initialization.
- GitHub Actions run `52915730901` at commit `277ee93cc330a3808e353a9c22e37125cdc91eb2` passed: Ruff clean; **519 tests passed, 22 subtests passed**.
- This aligns local chat/audit handling with the no-persistent-local-records requirement. A durable compliance audit must be provided by the approved LMS/BSS deployment; this in-memory buffer is not a substitute for a permanent audit system.



### Spreadsheet formula-injection protection — 2026-12-31

- Added a shared export sanitizer for LMS result DataFrames. Text cells beginning with spreadsheet formula prefixes (`=`, `+`, `-`, `@`) or control-character formula entry are prefixed with an apostrophe before export.
- Applied the same safe projection to CSV downloads, TSV downloads, and the copyable TSV view. Typed numeric values remain numeric; the source DataFrame and on-screen display are not mutated.
- GitHub Actions run `52915936250` at commit `6397140d476baab6591447b8661e6cb07fed0fc5` passed: Ruff clean; **535 tests passed, 22 subtests passed**.
- This protects downloaded/copied spreadsheet data from formula execution. It does not replace role-based export authorization, which remains blocked on the trusted BSS permission contract.



### Query-audit input bound — 2026-12-31

- Query audit now applies the same 2,000-character and malformed-input guard before masking/retaining a query. Oversized or SQL-injection-pattern input is rejected before it can consume the bounded in-memory audit buffer.
- Moved audit recording inside the UI's normal search error boundary so rejected input produces the normal visible error state instead of escaping the interaction handler.
- GitHub Actions run `52916235340` at commit `5a0a79e79db3bee5507568870971114876cb6b1f` passed: Ruff clean; **536 tests passed, 22 subtests passed**.



### Safe user-facing database/provider error handling — 2026-12-31

- Added a shared UI error-message policy. SQLAlchemy errors no longer expose generated SQL, bind values, or Oracle internals; HTTP errors no longer expose provider URLs/payload details; Pydantic validation errors no longer echo rejected input values.
- Application-generated validation messages remain actionable where they are safe to display.
- Added regression tests with simulated database bind values, provider URLs, and rejected sensitive input.
- GitHub Actions run `52916436401` at commit `e5f6c721a46d9d55615c415bfb2cf7606aca805f` passed: Ruff clean; **540 tests passed, 22 subtests passed**.


### Deep-filter SQL compilation coverage checkpoint — 2026-12-31

- Added an Oracle-registry-wide regression that iterates every registered physical filterable field and compiles every supported operator through the actual SQLAlchemy Oracle query builder. The test verifies a WHERE predicate is emitted and value-bearing operators retain bind parameters; a separate regression covers NULL predicates across the same physical field inventory.
- The first CI attempt exposed a Ruff import-order failure in the new test. Corrected it without changing production behavior.
- GitHub Actions run 691 (52928506984) at commit c3330c67a08e86638ce5d904bee542287836c04b passed: Ruff clean; **547 tests passed, 22 subtests passed**.
- This closes the static SQL-compilation regression gate for registered physical filterable fields. It does not prove execution against LMS-Test-DB, business correctness of unverified report predicates, or role/location permission enforcement. Those remain separate release gates; do not mark the project complete based on CI alone.
