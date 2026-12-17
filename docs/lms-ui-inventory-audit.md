# LMS UI inventory audit — first authenticated capture

## Evidence and scope

Source: user-supplied authenticated LMS UI inventory JSON captured from the test LMS on 16 December 2026. The file reports 37 page visits and 37 captured page objects.

Deduplicating exact page URLs gives **36 unique URLs**: 35 LMS routes plus the BSS portal root. The Dashboard was visited twice. This is a route inventory, not 37 unique modules.

The capture contains visible page titles/headings, form labels, input metadata, select labels/options, visible table headers, navigation labels, and button labels. It does not contain form values or submitted business records. However, some dropdowns contain large personal-name lookup lists (including one 2,158-option advocate list). Those option values are deliberately not reproduced in this report and the raw JSON must remain local; do not commit it to GitHub.

The capture is a snapshot of the user's authenticated test account and visible menu permissions. It does not prove that no other role-specific pages exist.

## Capture totals

| Measure | Observed |
|---|---:|
| Page visits / page objects | 37 |
| Unique URLs | 36 |
| Unique LMS routes (excluding portal root) | 35 |
| Duplicate route visit | Dashboard |
| Unique LMS routes with form labels | 34 |
| Unique LMS routes with at least one result table | 27 |
| Result table instances across unique routes | 30 |
| Add Case route | Captured, but no form labels, inputs, selects, or result headers captured |
| Total table-column labels across unique routes | 500 |
| Total visible form labels across unique routes | 279 |
| Dropdown/select controls | 94 |
| Input controls | 182 |

Note: counts exclude the portal root and count distinct LMS routes, not individual tables. Several pages contain multiple result tables (notably Theft Ageing and Cases up to 1 Lac).

## Captured route inventory

| LMS route | Captured screen | Visible filters / form evidence | Result headers |
|---|---|---|---|
| /app/lms/dashboard | Dashboard; Pending Cases by Amount Involved; FIR Registered Cases | Party Office, Circle, Division, Sub Division, From, To | No table headers captured |
| /app/lms/add-advocate | Add Advocate | Advocate Type, Title, Advocate Name, Father Name, Contact No, Email, CNIC, NTN No, Station, Chamber / Office Detail, Account Number / IBAN, Bank Name, Appointment Type, Definite / Indefinite, Date of Appointment, Authority Name, Notification No, PDF document | No table |
| /app/lms/advocate-details | Advocate Details | Advocate Type, Advocate Name, Station, Appointment Type, File No, Contact No, Appointment Date range, Expiry Date range, Status | 23 columns |
| /app/lms/add-case | Add Case | No fields or inputs captured | No table |
| /app/lms/direction-cases | Direction Cases | Search, Compliance Status, Received From/To, Overdue only | 15 columns |
| /app/lms/daily-diary | Daily Diary | Hearing Date, Search cases, Court, Counsel, Party Office, Circle, Division, Sub-Division | 12 columns |
| /app/lms/case-details | Case Details | 27 visible filter labels covering office geography, case type/nature/status, parties, dates, advocate, court, judge, and identifiers | 38 columns |
| /app/lms/archived-cases | Archived Cases | Same captured 27-filter structure as Case Details | 38 columns |
| /app/lms/upto-1lac-cases | Cases up to 1 Lac (case listing) | Same captured 27-filter structure as Case Details | 38 columns |
| /app/lms/fee-bills | Fee Bills | File, engagement letter, case number/title, diary, bill submission date range, advocate, fee bill approved | 24 columns |
| /app/lms/party-offices | Party Offices | Party Office name, Circle, Division, Subdivision, Instructions | 4 columns |
| /app/lms/court-clerk-info | Court Clerk Info | Clerk/User Name, Designation | 6 columns |
| /app/lms/clerk-compliance | Court Clerk Compliance | Designation, Grace days, Office Level, Circle, Division, Sub-Division | No table headers |
| /app/lms/add-court | Add Court | Court Category, Court Name | 3 columns |
| /app/lms/consumer | Consumer Profile Search / Find Customer Profile | Search By; identity input | No table |
| /app/lms/reconcile-cases | Reconcile Cases | Circle, Division, Sub Division, Party Office, Reference No, Deferred date range/by, Court/Authority, minimum deferred amount, sort, show, still-deferred toggle | 15 columns |
| /app/lms/report-adv-efficiency | Advocate Efficiency Report | Year, Advocate Type/Name, Contact No, Station, Appointment Type, appointment/expiry ranges, Status | 16 columns |
| /app/lms/counsel-report | Counsel-wise Report | Counsel, Cases, Instituted From/To | No table headers |
| /app/lms/office-wise | Office-wise Case Tracking | Office name/code, Office level | 8 columns |
| /app/lms/stay-orders | Stay Orders Over 6 Months | Stay operative for more than; custom threshold option | No table headers |
| /app/lms/stay-vacated | Recovery Report | Stay, Vacated/Dismissed date range, Payment Status, Connection Status, Billing Verification, Settled, Case Status, Pending-only toggle | No table headers |
| /app/lms/theft-ageing | Theft Cases: Ageing | Age since FIR, Investigation/Challan Stage, Circle | 2 tables; 27 columns total |
| /app/lms/theft-convictions | Theft Cases: Convictions & Recovery | Recovery | 18 columns |
| /app/lms/non-panel-advances | Advocate Fees & Advances | Advocate Type/Name, Date range | 8 columns |
| /app/lms/monthly-payment-dues | Monthly Payments Due | Month, From/To Date, Advocate | 15 columns |
| /app/lms/status-wise | Status-wise Report | Circle, Division, Sub Division, Court, Institution Date range | 7 columns |
| /app/lms/upto-1lac | Cases up to 1 Lac (summary/report) | Circle, Division, Sub Division, Case Status, Institution Date range | 3 tables |
| /app/lms/pending-case | Pending Cases | Institution Date, Entry Date, Next Hearing date ranges, Advocate | 16 columns |
| /app/lms/unattended-cases | Unattended Cases | Institution/Entry/Next Hearing ranges, Case No, Reference No, File No, Circle, Division, Sub Division, Case Status | 35 columns |
| /app/lms/cases-by-reference | Civil & Criminal Cases by Reference | Reference Number, Case Type, Entry Date range, Next Hearing range | 42 columns |
| /app/lms/initiated-case | Initiated Cases | Institution/Entry/Next Hearing ranges, Advocate, Include all stages | 19 columns |
| /app/lms/assistant-report | Assistant Performance | Assistant, Date From/To | 3 columns |
| /app/lms/report-court-clerk | Court Clerk Report | Designation | 7 columns |
| /app/lms/colored-report | Color Wise Cases Report | Institution/Entry/Next Hearing ranges, Advocate Type/Advocate, Office, Color Wise | 10 columns |
| /app/lms/decided-cases | Decided Cases | Institution/Decided/Entry/Next Hearing ranges, Advocate Name, Office, Decision Status | 33 columns |

The portal root (/) showed a BSS migration notice and is not an LMS business screen.

## UI-to-Oracle reconciliation against the current approved registry

This is a first-pass reconciliation against the current code manifest `app/database/oracle_lms_schema.py`, not a claim that all 1,550 physical Oracle columns have been reconciled. The manifest is intentionally fail-closed: only reviewed logical fields are exposed. Similar labels alone do not establish a mapping.

| UI area / field group | Candidate Oracle source in current manifest | Reconciliation status |
|---|---|---|
| Case number, title, plaintiff, defendant, institution date, file number, diary number/date, reference number, computer number/date, printing date, FIR number/date, police station, judge name, remarks, fees, stay fields | `Cases` via logical `case` entity | Direct field mappings exist for many fields; each displayed field still needs a per-column parity check |
| Advocate name/type, appointment type/date, expiry date, title, father name, duration, authority, notification and advocate file number | `AdvocateInformation` via logical `advocate` entity | Mapped fields exist; case-to-advocate LEFT OUTER relationship is live-approved |
| Advocate contact, email, CNIC, NTN, bank/account, chamber/address, document | `AdvocateInformation`: `ContactNo`, `Email`, `CNIC`, `NTNNo`, `BankAccountNo`, `BankName`, `Address`, `DocumentName`, `DocumentPath` are mapped | These UI fields must remain available in results and filters. Verify exact UI-to-column parity; mask sensitive values only before LLM processing. |
| Case status labels | `Cases.Status` and `Cases.CaseStatusId` both exist in the manifest | **Unresolved semantic mapping.** Numeric `Status` must not be assumed to be the UI status lookup; report predicates also require independent evidence |
| Case Type labels (Civil, Criminal, etc.) | `Cases.CaseType` | Numeric-to-label lookup not established; blocked from label interpretation until exact lookup is proven |
| Nature of Case / Nature of Dispute | `Cases.NatureOfCaseId`, `Cases.NatureOfDisputeId` | Lookup-backed candidates; lookup keys, labels, active rows and integrity still need validation |
| Next Hearing, last hearing, proceedings/orders, hearing comments, deferred/recovered amounts | `CaseProceeding` via logical `case_proceeding` | Case-to-proceedings one-to-many relationship is live-approved; latest/current/aggregate semantics and tie handling remain report-specific |
| Court Name | `Courts` entity exists | No approved Cases-to-Courts relationship; current `Cases.CourtId` match quality is inadequate. Do not join |
| Circle / Division / Sub-Division | `Cases.SubdivisionCode` and office-related tables are candidates | Hierarchy mapping and exact source semantics unresolved; no hierarchy join approved |
| Party Office | `PARTYOFFICES` is mapped with all 9 physical columns; `Cases.PartyOfficeId` candidate key is recorded | Party Offices is independently searchable. Case join remains disabled pending live match-rate and row-preservation validation. |
| Direction case file/WP/title/order/received/deadline/nature/action-by/status/remarks | `DirectionCases` via `direction_case` | Field mappings exist; UI-to-field parity still needs confirmation |
| Direction action/compliance history | `DirectionCaseActions` via `direction_case_action` | Table currently empty in test DB; no approved relationship. Do not imply action-history coverage |
| Clerk name / designation | `TBL_CourtClerk` and `TBL_CourtClerkDesignation` | Clerk-to-designation LEFT OUTER relationship is live-approved |
| Clerk user name / mobile / office code | `TBL_CourtClerk`: `MobileNo`, `OfficeAddressId`, `UserIdRef` mappings exist | Keep original-LMS fields available; verify exact column parity and mask mobile values before LLM processing, not from user-facing results. |
| Office name / office status / subdivision code | `Offices` via `office` | Entity fields mapped; relationship to Cases and Party Offices is not approved |
| Advocate payments | `AdvocatePayments` via `advocate_payment` | Table was empty in the validated test DB; not a usable report source yet |
| Consumer identity and billing/deferment data | `TBL_CUSTOMERS` (19/19), `TBL_CIBS_DEFERMENTS` (27/27), `TBL_CIBS_DEFER_WITHDRAWALS` (11/11), and `TBL_CIBS_USERS` (5/5) mapped | Consumer and CIBS records are independently searchable. Customer/user/parent-document joins remain disabled until read-only validation; remaining AMS billing/meter report sources and formulas still need reconciliation. CIBS reference numbers are masked before LLM processing. |
| Documents, Actions, export/download, entered-by identity | No scalar mapping implied by the UI headers | UI action or document metadata; unresolved and not automatically searchable |

### Relationship gates already passed

Only these three paths are approved in the current registry:

1. Case → AdvocateInformation: many-to-one LEFT OUTER; unmatched case references remain visible with NULL advocate data.
2. Case → CaseProceeding: one-to-many INNER; parent-key pagination and separate bounded child results are required.
3. Court Clerk → Designation: many-to-one LEFT OUTER; preserves all clerk rows.

No new join is approved by this UI audit. In particular, Court, Office, Party Office, Direction Case Actions, Consumer, and report-specific lookup joins remain blocked until their own live evidence is accepted.

## Report-specific parity gaps

| Report / screen | UI evidence captured | Current implementation evidence / open gate |
|---|---|---|
| Pending Cases | 7 filters, 16 output columns | Date aggregate checks already match Institution Date and Institution+Entry counts; Entry Date source is still a candidate; Next Hearing differs from the LMS by 94 cases alone and 29 with all three date filters. Exact Pending predicate and row-level parity remain unresolved |
| Unattended Cases | 13 filters, 35 output columns | Predicate, date semantics, output derivations and parity not yet proven |
| Initiated Cases | 8 filters, 19 output columns | Include-all-stages behavior and report date semantics need parity evidence |
| Decided Cases | 11 filters, 33 output columns | Decision status, date semantics, and fee/action columns need exact source/business-rule mapping |
| Civil & Criminal by Reference | 6 filters, 42 output columns | Advocate contact/address columns are visible but restricted; case type and reference semantics need validation |
| Color Wise Cases | 10 filters, 10 output columns | Color thresholds and Red (>6 months) business rule need report-level parity; large advocate option list is not copied here |
| Advocate Efficiency | 11 filters, 16 output columns | Win/loss/total/percentage/assigned/activity calculations need source and formula validation; contact field restricted |
| Counsel-wise | 4 filters | `CounselEngagements` (9/9 columns) is now mapped independently; test DB was previously empty, so report output/joins still require live validation. |
| Office-wise Tracking | 2 filters, 8 output columns | Office hierarchy and category totals need exact source/formula validation |
| Stay Orders > 6 Months | Threshold selector | No output headers captured; stay-status/date rules need evidence |
| Recovery Report | 9 filters | No output headers captured; billing/connection/payment sources require separate approval |
| Theft Ageing | 3 filters, 2 tables | Age buckets, investigation stage and challan logic need report parity |
| Theft Convictions & Recovery | 1 filter, 18 output columns | Recovery, detection and sentence sources/formulas need validation |
| Advocate Fees & Advances | 4 filters, 8 output columns | Fee arithmetic and allocation need validation; AdvocatePayments table empty |
| Monthly Payments Due | 4 filters, 15 output columns | Payment and dispatch source needs validation; AdvocatePayments table empty |
| Reconcile Cases | 13 filters, 15 output columns | Customer/deferment data path and report logic not approved |
| Status-wise | 6 filters, 7 output columns | Grouping, status mapping and financial aggregates need validation |
| Cases up to 1 Lac | 6 filters, summary tables and case detail table | Threshold and report predicate need validation |
| Court Clerk Report | 1 filter, 7 output columns | `TBL_CourtClerk.MobileNo` is mapped and user-visible; phone values are masked before LLM processing. Report parity still requires validation. |
| Assistant Performance | 3 filters, 3 output columns | Assistant identity and case-count attribution need source validation |
| Daily Diary | 8 filters, 12 output columns | Proceeding mapping exists; court/counsel/party-office mappings and date/row semantics need validation |
| Fee Bills | 9 filters, 24 output columns | Cases fee fields plus `CounselEngagements` (9/9) and `CaseApproval` (8/8) are mapped independently. Bill submission date, engagement-letter date, fee amount, payment type and Fee Bill Approved semantics remain unresolved; do not alias similar columns without evidence. |
| Counsel Engagement / Case Approval | Fee Bill and Counsel-related screens | `CounselEngagements` (9/9) and `CaseApproval` (8/8) are mapped independently; their candidate joins to Cases/Advocates remain disabled pending aggregate read-only validation. |
| Direction Cases | 5 filters, 15 output columns | Parent fields mapped; action history table empty and no action relationship approved |
| Party Offices | 5 form fields, 4 output columns | `PARTYOFFICES` (9/9 columns) and `PartyOfficeInstructions` (8/8 columns) are independently mapped. The declared Instructions-to-OfficeAddress join remains disabled pending live row-preservation validation. |
| Multi Office Cases | Relationship-backed case/office-address data | `MultiOfcCases` (3/3 columns) is independently mapped. Its declared Cases and OfficeAddress joins remain disabled pending live row-preservation validation. |
| Consumer Profile Search | Identity search selector with six identifier types | `TBL_CUSTOMERS` all 19 physical columns are mapped; reference/contact identifiers are masked before the LLM. Validate profile lookup semantics and report parity against the original UI. |
| Add Court | Category/name form and 3-column list | Read-only search is not a write capability; court category lookup and Cases relationship unresolved |
| Clerk Compliance | 6 filters | No result headers captured; compliance rule/source not mapped |
| Dashboard | 6 filters and two chart headings | Aggregation definitions and chart data sources not captured |

## Capture limitations and quality observations

- Add Case rendered a heading but no fields. It is not an audited form yet.
- Counsel-wise, Stay Orders and Recovery Report had filter labels but no result table headers in this capture.
- Some date inputs have no associated accessible label in the captured DOM; their exact UI field identity must be confirmed from the page layout or accessible label mapping, not guessed from input order.
- Some select labels are implementation names (for example, camelCase field identifiers) or blank. Their display labels need reconciliation.
- The crawler captured dropdown option labels. One advocate dropdown contained 2,158 entries. The raw JSON is an internal artifact and must remain out of Git; only option counts or approved non-personal lookup vocabularies should be used in shared documentation.
- The captured pages include navigation to every listed route, but role-based access may hide other LMS pages.
- The UI capture does not reveal export-only columns, hidden tabs, modal forms, action details, or report SQL.

## Next audit actions

1. Obtain/inspect the local Oracle full-schema export (112 tables / 1,550 columns) and reconcile the full physical catalogue, not just the current allowlist.
2. Produce a row-per-UI-field mapping ledger with exact source table/column, datatype, sensitivity, key/lookup/relationship evidence, and a status for every field.
3. Close the high-priority Case Management gaps first: status lookup, case type lookup, nature lookups, court source, office hierarchy, Party Office, and Pending/Unattended/Initiated/Decided report parity.
4. Inspect Add Case and pages with missing result headers through safe UI metadata capture; do not submit or mutate forms.
5. Finish remaining AMS billing/meter and report-specific field mappings. Keep all original-LMS fields user-visible and apply sensitive-value masking only before LLM processing.
6. Update the Smart Search allowlist only after the field and relationship evidence gates pass.

## Complete UI control ledger refresh

The earlier first-pass CSV contained the 279 form labels and 496 of the 500 table-column labels. Four headers from Theft Ageing and Cases up to 1 Lac were missing. The refreshed local artifact `lms_ui_oracle_reconciliation_full.csv` now contains **1,056 rows**:

- 500 table-column labels, with table and position metadata;
- 279 form labels;
- 94 dropdown/select controls, with option counts only;
- 182 input controls, with input type and placeholder metadata;
- one explicit Add Case capture-gap row.

Dropdown option text is deliberately omitted from the refreshed CSV. The raw UI capture includes large advocate-name option lists, which are not needed to establish the existence of a lookup control and should not be redistributed as a mapping artifact. The file contains no selected form values or business rows.

The prior first-pass candidate set had 192 `mapped_candidate` row occurrences representing 37 distinct exact table/column pairs; 56 `relationship_backed_candidate` row occurrences representing eight distinct table/column pairs. These remain candidates, not semantic approvals. A source column can exist physically while representing a different business concept.

## Physical schema cross-check — prepared, awaiting local input

The user's local Oracle exporter previously reported 112 tables and 1,550 columns. The actual JSON export bytes are not attached to this audit session, so this turn has not independently checked the candidate names against all 1,550 physical columns.

An offline validator is now available at `scripts/reconcile_lms_ui_oracle_schema.py`. It consumes the refreshed CSV and `.local_audit/oracle_schema/oracle_full_schema_inventory.json`, checks exact-case table/column existence and reports all columns not mentioned by the current candidate map. It performs no Oracle connection and reads no business rows. Even a candidate that exists in the metadata is reported as metadata existence only; it does not approve the semantic mapping, a join, sensitivity, or Smart Search exposure.

To run it on the workstation after pulling the code, save the downloaded full CSV as `.local_audit/lms_ui_oracle_reconciliation_full.csv` and run:

~~~cmd
git pull --ff-only origin oracle-readonly-foundation
uv run python -m scripts.reconcile_lms_ui_oracle_schema
~~~

Outputs are created locally under `.local_audit/reconciliation/`:
- `lms_ui_oracle_schema_validation.csv`
- `oracle_columns_not_referenced_by_ui_candidates.csv`
- `lms_ui_oracle_schema_validation.md`

These generated audit files should remain local and must not be committed to GitHub.

## Completion status

**First-pass UI route and visible-field inventory: complete for the supplied 37-page capture.**

**Full LMS-to-Oracle field reconciliation: in progress.** The current manifest supports a subset of case, advocate, proceeding, direction, clerk, office and court fields. The remaining physical catalogue and many report/lookup fields are not yet reconciled.

**Smart Search report parity: partial.** Pending Cases has known aggregate evidence and unresolved semantics; other report pages are inventoried but not accepted as parity-complete.

The raw authenticated UI JSON and full Oracle schema export remain local under `.local_audit/`; neither should be committed to the repository.
