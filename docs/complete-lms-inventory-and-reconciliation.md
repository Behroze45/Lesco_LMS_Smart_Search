# Complete LESCO LMS inventory and reconciliation

## Objective

Build an evidence-backed inventory of the original LMS before declaring Smart Search module coverage complete. Scope includes every module, submenu, form, report, visible result grid, lookup/dropdown, and the columns displayed by the original application.

This work extends the existing Oracle read-only foundation. It does not restart Phase 3, replace the current schema registry, or enable newly discovered tables and joins automatically.

## Evidence layers

1. **Original LMS UI inventory** — actual authenticated pages, module navigation, screen headings, visible grid headers, form labels, dropdown option labels, and filter controls.
2. **Oracle physical schema inventory** — all accessible tables, columns, data types, declared keys, and foreign-key metadata. The existing schema discovery matrix records a 112-table metadata scan across 33 module/report profiles; it is a starting point, not proof of UI usage.
3. **UI-to-database reconciliation** — each original UI field mapped to an exact Oracle table/column or marked lookup-backed, relationship-backed, UI-only, unresolved, or not found.
4. **Smart Search coverage** — each screen/report classified as supported, partially supported, blocked by evidence, or not implemented. Search output columns and export columns are checked separately.

## Known original LMS scope (provisional until UI capture)

### Workflows / modules previously observed

- Launcher and Dashboard
- Advocate Panel: Add Advocate, Advocate Details
- Case Management: Add Case, Direction Cases, Daily Diary, Case Details, Fee Bill, Party Offices
- Court Clerk
- Add Court / court lookup (read-only discovery only)

### Reports previously supplied or discovered

- Search Consumer
- Billing Parameters
- Meter Reading
- Billing Details
- Payment Details
- Customer Data Summary
- Reference Number History
- Deferments (CIBS)
- Reconcile Cases
- Advocate Efficiency Report
- Counsel-wise Report
- Office-wise Tracking
- Stay Orders > 6 Months
- Advocate Fees & Advances
- Monthly Payments Due
- Pending Cases Report
- Unattended Cases Report
- Civil & Criminal by Reference
- Newly Initiated Reports
- Assistant Work Report
- Court Clerk Report
- Colored Case Report
- Decided Cases

No separate Consumer Reports section was observed in the user's earlier LMS session. The browser inventory must confirm the actual available menu rather than assume this list is exhaustive.

## Local authenticated UI capture

The script scripts/capture_lms_ui_inventory.py opens a visible Chromium browser with a persistent local profile. The operator logs in directly to the original LMS; credentials and cookies remain on the workstation.

The crawler:
- visits same-origin HTTP(S) links only;
- reads page titles, headings, breadcrumbs, table/grid headers, visible form labels, dropdown option labels, input metadata, navigation labels, and button labels;
- does not read business row values or form values;
- does not submit forms, click action buttons, or invoke Add/Save/Update/Delete actions;
- writes JSON and CSV metadata files under .local_audit/ by default.

For collapsed navigation, expand the LMS sidebar/menu groups before pressing Enter in the terminal. Only navigation links are followed; buttons are recorded but never clicked. The crawl is capped at 150 pages by default and can be raised to 500.

### Run on the workstation

First export the complete Oracle physical schema (all tables, columns, declared PK/unique/FK constraints, and indexes). This reads Oracle dictionary metadata only:

~~~cmd
uv run python -m scripts.export_oracle_full_schema_inventory
~~~

It creates JSON, CSV, and Markdown files under .local_audit/oracle_schema/.

Install the Playwright browser once:

~~~cmd
uv run --with playwright python -m playwright install chromium
~~~

Run the capture (replace the URL with the actual LMS login/home URL):

~~~cmd
uv run --with playwright python -m scripts.capture_lms_ui_inventory --start-url "https://YOUR-LMS-HOST/"
~~~

The script creates:
- .local_audit/lms_ui_inventory.json
- .local_audit/lms_ui_inventory.csv

These are local audit artifacts and should not be committed to the repository because they describe an internal application.

## Reconciliation rules

- A UI label is not mapped to a database field based on similar wording alone.
- A numeric code is not displayed as a business label until its exact lookup key, label column, active-state behavior, and reference integrity are verified.
- A relationship is not enabled from matching column names alone. Validate key uniqueness, cardinality, NULLs, unmatched references, duplicates, and row-preservation semantics.
- One-to-many details must use a documented latest/current/aggregate rule or remain separate result sets; never multiply parent rows silently.
- UI controls such as Documents, Actions, edit buttons, and download links are not treated as scalar database fields.
- Every field present in the original LMS UI/forms/reports, including sensitive identifiers, contact/bank details, document metadata/paths, and customer/billing fields, must remain available in Smart Search results and filters when its exact source mapping is verified. Mask sensitive values before they reach the LLM; keep exact-value restoration and parameterized Oracle filtering inside trusted Python. Never send raw identifiers or secrets to the LLM. Credentials, passwords, tokens, and authentication secrets are never searchable or exposed.
- Existing LMS reports are not considered matched until their filters, date semantics, totals, displayed columns, and pagination behavior have been compared against the authorized test system.
- Oracle discovery remains metadata-first and read-only. No writes, stored-procedure execution, or broad business-row dumps are part of the inventory.

## Required deliverables

| Artifact | Contents |
|---|---|
| complete_lms_module_inventory.md | Confirmed module, submenu, screen, and report list |
| original_lms_ui_fields.json / CSV | Captured UI headers, labels, filters, dropdowns, and routes |
| oracle_full_schema_inventory.md | Physical tables, columns, data types, keys, and constraints |
| lms_field_database_mapping.csv | UI field to Oracle source mapping with evidence and status |
| lms_relationship_validation.md | Validated relationships, cardinality, unmatched/duplicate evidence, and exclusions |
| smart_search_coverage_report.md | Screen/report coverage, query behavior, output columns, export, and gaps |

## Completion criteria

The LMS-wide audit is complete only when every accessible module/screen/report has an inventory entry; every visible field has a source or explicit unresolved/UI-only classification; every enabled lookup and relationship has live evidence; and each Smart Search capability has regression and parity evidence. A metadata candidate or a successful SQL query alone is not completion.
