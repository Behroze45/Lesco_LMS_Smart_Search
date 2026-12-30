# LMS UI-to-Oracle Physical Reconciliation — 2026-12-30

## Evidence reviewed

- Authenticated UI capture: `lms_ui_inventory.json`
- Field reconciliation ledger: `lms_ui_oracle_reconciliation_full.csv`
- Metadata-only Oracle export: `oracle_audit_exports.zip`
  - `oracle_full_schema_inventory.json`
  - `oracle_physical_column_coverage.csv`

The Oracle export source is `ALL_TABLES`, `ALL_TAB_COLUMNS`, `ALL_CONSTRAINTS`, and `ALL_INDEXES`. It explicitly records `business_rows_selected: false` and `schema_modified: false`; it contains schema metadata only, not business rows and not DDL changes.

## UI capture coverage

| Measure | Observed |
|---|---:|
| Authenticated pages visited/captured | 37 |
| Unique routes represented in reconciliation ledger | 35 |
| Reconciliation ledger rows | 1,056 |
| Result-grid/table headers | 500 |
| Form labels | 279 |
| Select controls | 94 |
| Input controls | 182 |
| Explicit screen-capture gap rows | 1 |

The capture scope is visible labels and UI structure. It intentionally excludes table-row links and form values. Select option values are not present in the reconciliation CSV, so dropdown option/lookup parity is not yet closed. Tabs/modals and any UI not reached by the crawl also remain subject to authenticated manual reconciliation.

## Physical Oracle inventory

| Measure | Observed |
|---|---:|
| Oracle schema owner | LMS |
| Physical tables | 112 |
| Physical columns | 1,550 |
| Physical-column coverage rows | 1,550 |
| Columns in the Smart Search allowlist | 226 |
| Columns not represented in the allowlist | 1,324 |

Coverage classification:
- `mapped_allowlisted`: 226 columns, currently marked `displayable` pending semantics/permissions review.
- `table_not_in_registry`: 1,324 columns, currently `not_exposed`.

The 1,324 columns outside the registry are not automatically approved for exposure. Each requires a named workflow, sensitivity review, key/relationship validation, and explicit field policy before it can become searchable or displayable.

## Candidate-to-physical-column check

The reconciliation ledger contains 380 rows with both an Oracle table candidate and an Oracle column candidate:
- `mapped_candidate`: 194
- `relationship_backed_candidate`: 75
- `candidate_source_lookup_unresolved`: 22
- `entity_mapped_relationship_unapproved`: 8
- `unresolved_status_semantics`: 19
- Additional candidate pairs across other statuses: included in the total of 380.

All 380 candidate table/column pairs exist with exact case-sensitive names in the exported physical Oracle inventory. This verifies physical column existence only. It does **not** prove that a candidate is the correct business source, that a lookup label is correct, that a join is approved, that a field is permitted for a role, or that report totals match the original LMS.

## Reconciliation status

1. The captured UI inventory and physical Oracle metadata exports are now available together and can be used for the full cross-audit.
2. Exact physical existence is confirmed for every table/column pair currently recorded as a candidate in the 1,056-row UI reconciliation ledger.
3. Task 2 remains open: confirm all accessible UI tabs/modals, dropdown option sets, hidden/conditional controls, and export columns against the authenticated LMS.
4. Task 3 remains open: validate business semantics, constraints/cardinality, null/unmatched/duplicate behavior, lookup labels, and approved relationship direction for every UI-backed field.
5. Task 5 remains open: test natural-language filterability for every eligible mapped field and type/operator; physical presence alone is not filterability approval.
6. Do not promote unresolved or candidate-only rows into the executable allowlist solely because the physical column exists.

## Safety

- No business row values were selected or included in the export.
- No Oracle DDL or data modifications were performed.
- This audit does not approve any new table, field, relationship, or sensitive-data exposure.


## Business-rule and authorization evidence from the LMS Developer Guide

The authoritative guide states that Smart Search must reuse shared LMS rules rather than independently redefining them.

### Case categories and status IDs

- Open: not decided and not returned.
- Initiated: Open with no counsel.
- Live: Open with counsel.
- Pending (report/card): status is not 10 or 11.
- Decided: statuses 10, 11 or 18.
- Archived: status 12, no counsel, and both filed and entered at least three months ago.
- Unattended: Live, with no next hearing date or a next hearing date more than three days past.
- Status IDs: 1–9 and 15–17 are court stages; 10 Decision Against; 11 Decision In Favour; 12 Initiated; 13 Pending; 14 Return; 18 Direction Issued.

The guide explicitly says every screen must use `CaseRules` so category counts remain consistent. The Smart Search repository currently has deterministic predicates in its report code; they are not accepted as parity until compared with the original `CaseRules` implementation.

### Authorization and location scope

- Request flow: `auth:sanctum` login, LMS module access, route permission middleware, controller-side location scope, then BSS activity logging.
- Permission and location are separate controls; hiding a menu in the frontend is not authorization.
- All-case roles and office types have broad access; advocates are limited to assigned cases; other users are restricted to locations assigned in BSS admin.
- An XEN receives the whole division; multiple locations may be combined; no valid location deliberately means no cases.
- New report queries must reuse `CaseController::partyOfficeScope()`; single-case access must use `caseVisibleTo()`.

### Office-wise report caution

The current Smart Search Office-wise code classifies its `Pending` count as Open cases with counsel (the guide's Live category). The guide separately defines the general Pending report/card as status not in (10, 11). These definitions are not interchangeable. The exact Office-wise controller/report query is still required before changing or accepting the Office-wise `Pending` calculation.

### Other verified rules relevant to report parity

- Stay values: 0 declined, 1 granted, 2 vacated; every change is logged.
- A recovery-pipeline flag opens for declined/vacated stay or a decision in favour, and closes when paid/settled or when the stay/decision is reversed.
- New user inputs must use bound parameters. Mixed-case Oracle identifiers must be quoted exactly.
- Do not wrap indexed `TBL_CUSTOMERS` columns in functions; the guide warns this causes a full scan.
- The LMS and BSS use separate Oracle sessions; an LMS transaction does not cover BSS users, roles or audit logs.

These rules improve the evidence base for Task 4 but do not close it: original source implementations and representative report fixtures are still required.
