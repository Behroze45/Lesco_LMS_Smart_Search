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
