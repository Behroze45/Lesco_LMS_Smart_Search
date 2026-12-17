# Phase 1 — LMS Business Schema Discovery Matrix

## Phase 1 exit objective

Create one traceable inventory connecting every supplied LMS module/report to its Oracle source candidates, exact schema evidence, key/relationship confidence, sensitivity decision, and remaining business-definition gaps.

This is a discovery register. A candidate source is not an approved search entity, and metadata similarity is not proof that a report uses a table.

## Discovery baseline

| Item | Current evidence | Status |
|---|---|---|
| LMS Oracle object catalog | 102 distinct table objects; 1,333 columns | Cataloged |
| Supplied constraint export | 87 objects represented; 15 have no constraint rows in that export | Cataloged; export completeness caveat retained |
| Declared constraints | 60 PK, 7 UNIQUE, 8 enabled/validated FK constraints in supplied exports | Reviewed |
| LMS functional scope | 23 supplied reports plus module workflows listed below | Inventoried |
| Explicit Oracle search mappings | 26 entities | Current reviewed manifest; local runtime validation pending for latest additions |
| Executable cross-entity joins | Case → AdvocateInformation LEFT OUTER; Case → CaseProceeding INNER; Court Clerk → Designation LEFT OUTER | Enabled only after live read-only validation; other joins remain fail-closed |
| Report-to-source parity | Heuristic source discovery exists; exact existing-LMS report SQL/filter/output parity is not established for every report | Open evidence gate |

## Oracle object disposition

The 102-object catalog is classified in `docs/oracle-object-catalog.md`. Preserve exact Oracle spelling and case; similarly named objects are separate objects.

- Core legal transactional candidates: `AdvocateInformation`, `AdvocatePayments`, `Cases`, `CaseProceeding`, `DirectionCases`, `DirectionCaseActions`, `CounselEngagements`, `CaseAttachments`, `MultiOfcCases`, `PARTYOFFICES`, `PartyOfficeInstructions`.
- Reviewed, mapped standalone/supporting entities: `TBL_MD_TARIFFS`, `TBL_CourtClerk`, `TBL_CourtClerkDesignation`, `Courts`, `Offices`, `OfficeAddress`, `AreaOfPractice`, `CaseApproval`, and `Decisions`.
- Customer/billing/CIBS sources: `TBL_CUSTOMERS`, `CUSTOMERS`, `CUSTOMER_DATA`, `TBL_BILLDETAILS`, `TBL_BILLADJUSTMENTS`, `TBL_METERREADING`, `TBL_PAYMENTDETAILS`, `TBL_CIBS_DEFERMENTS`, `TBL_CIBS_DEFER_WITHDRAWALS`, `TBL_CIBS_USERS`, `TBL_CIBS_DEFER_SYNC`, plus operation-unit/tariff reference sources. These remain a separate privacy and query-cost approval gate.
- Historical, backup, duplicate, deleted, staging, authentication, authorization, session, audit, queue, cache, and migration objects remain excluded from general search as classified in the object catalog.

## Module and report source matrix

Status meanings:
- **Mapped**: exact object has an explicit allowlisted mapping and passed the recorded runtime metadata gate.
- **Candidate**: Oracle object is a plausible source from metadata/schema inspection, but its business role and report parity are not fully confirmed.
- **Unresolved**: current evidence does not establish the source or report formula.
- **Excluded/held**: source is intentionally not enabled due to sensitivity, ambiguity, missing validation, or query-cost risk.

| LMS module/report | Known source(s) / candidate(s) | Discovery status | Remaining Phase 1 evidence |
|---|---|---|---|
| Advocate Panel / Advocate Details | `AdvocateInformation`; `AreaOfPractice` | Mapped | Confirm LMS detail-screen field semantics and approved display fields against actual screen |
| Case Management / Case Details | `Cases` | Mapped | Confirm business labels, status meanings, date semantics, and detail-screen output |
| Pending Cases Report | `Cases`; possible status/proceeding sources | Candidate | Exact pending predicate, exclusions, date basis, expected columns/totals |
| Unattended Cases Report | `Cases`, `CaseProceeding` | Candidate | Exact last-activity rule, time window, status exclusions, report parity |
| Stay Orders > 6 Months | `Cases` stay-related fields | Candidate | Exact stay start/end/status logic and boundary date |
| Civil & Criminal by Reference | `Cases`; nature/type lookup candidates | Candidate | Exact case-type definitions and reference matching rules |
| Newly Initiated Reports | `Cases` | Candidate | Exact initiation date and inclusion/exclusion rules |
| Colored Case Report | `Cases`; possible status/decision fields | Candidate | Meaning of each color and the rule producing it |
| Decided Cases | `Cases`; `Decisions` | Mapped sources; report logic unresolved | Decision details are searchable as a separate entity using read-only Oracle ROWID pagination; no CaseId join is enabled without live relationship validation |
| Reconcile Cases | `Cases`; `query_file_information` candidate | Unresolved | Confirm reconciliation source, matching key and duplicate/history behavior |
| Daily Diary | `CaseProceeding` | Mapped | Confirm diary/hearing/order fields and date semantics against LMS screen |
| Case Approval workflow | `CaseApproval` | Mapped source | All eight physical columns are mapped; approval-status meanings and screen/report parity remain to be confirmed |
| Fee Bill | `AdvocatePayments`; possible case/advocate references | Mapped source only | Confirm fee/advance/balance calculations and bill output parity |
| Advocate Efficiency Report | `AdvocateInformation`, `CaseProceeding`, `Cases` | Candidate | Confirm allocation basis, activity counting, date window and grouping |
| Counsel-wise Report | `AdvocateInformation`, `Cases`, `AdvocatePayments`; `CounselEngagements` held | Candidate | Confirm canonical advocate allocation source and report formulas |
| Advocate Fees & Advances | `AdvocatePayments` | Mapped source only | Confirm amount categories, paid/advance/due calculations and period rules |
| Monthly Payments Due | `AdvocatePayments` | Candidate | Confirm due-date logic, monthly aggregation and unpaid/partial-payment rules |
| Direction Cases | `DirectionCases` | Mapped | Confirm workflow fields and status meanings |
| Clerk Compliance | `DirectionCaseActions`; clerk candidates | Candidate | Confirm action-to-direction/clerk relationship and compliance rule |
| Office-wise Tracking | `Offices`, `OfficeAddress`; `MultiOfcCases`, `PartyOfficeInstructions` held | Candidate | Validate live row/cardinality and business meaning before joins; review free text |
| Assistant Work Report | `DirectionCaseActions`, `USERS`/user-related objects | Unresolved | Identify authoritative assignment/work source; user/security fields remain excluded |
| Court Clerk / Court Clerk Info | `TBL_CourtClerk`, `TBL_CourtClerkDesignation` | Mapped separately | Confirm designation relationship and safe output fields; no join enabled |
| Court Clerk Report | Clerk tables; possible case/court source | Candidate | Confirm report grouping and whether a valid clerk-to-case/court relationship exists |
| Add Court / Court lookup | `Courts`, `NameofCourts_Auto` | Mapped standalone lookup only | Read-only information only; Cases.CourtId matching is not reliable; no write capability |
| Search Consumer / Customer Profile | `TBL_CUSTOMERS`, `CUSTOMERS`, `CUSTOMER_DATA` | Held | Establish source of truth, identifier matching, data-owner/privacy approval and safe fields |
| Billing Parameters | `CUSTOMER_DATA`, `TBL_MD_TARIFFS`, billing parameter candidates | Candidate/held | Confirm authoritative tariff/load/billing-parameter source and indexed access |
| Meter Reading | `TBL_METERREADING` was identified in prior table discovery; this report-profile scan found no high-signal metadata match | Unresolved/held | Inspect exact columns and naming manually; confirm customer key, meter identity, reading date/period and indexed access |
| Billing Details | `TBL_BILLDETAILS` | Candidate/held | Confirm bill-cycle/month semantics, amount fields and indexed customer lookup |
| Bill Adjustment Details | `TBL_BILLADJUSTMENTS` | Candidate/held | Confirm adjustment types, amount/date semantics and indexed customer lookup |
| Payment Details | `TBL_PAYMENTDETAILS` | Candidate/held | Confirm payment identity, reversal/adjustment semantics and indexed customer lookup |
| Customer Data Summary | `CUSTOMER_DATA` / customer master candidates | Candidate/held | Confirm authoritative source and summary fields |
| Reference Number History | `TBL_CUSTOMERS`, `TBL_CUSTOMER_OLD`, `TBL_CUSTOMER_STAGE`, `query_file_information` candidates | Unresolved/held | Establish actual history source and safe identifier-resolution path |
| Deferments (CIBS) | `TBL_CIBS_DEFERMENTS`, `TBL_CIBS_DEFER_WITHDRAWALS`, CIBS users/operation units | Candidate/held | Confirm DB-link/access path, lifecycle semantics, row-level scope and selective query plan |

## Relationship evidence and restrictions

| Relationship | Evidence currently available | Decision |
|---|---|---|
| `Cases.AdvocateId -> AdvocateInformation.AdvocateId` | Live read-only validation: Cases 51,066 rows; AdvocateInformation 2,217 rows; AdvocateId 0 NULL / 0 duplicate groups; 21,343 matched and 693 unmatched of 22,036 non-null references; LEFT OUTER JOIN returns 51,066 rows | Approved many-to-one LEFT OUTER JOIN; unmatched cases preserved |
| `Cases.CaseId -> CaseProceeding.CaseId` | Live read-only validation: 51,066 cases; 155,976 proceedings; proceeding ID non-null/unique; 155,976/155,976 references matched; INNER JOIN returns 155,976 rows; all 51,066 cases have proceedings | Approved one-to-many INNER JOIN; parent-key pagination and bounded separate child retrieval |
| `TBL_CourtClerk.DesignationId -> TBL_CourtClerkDesignation.CourtClerkDesignationId` | Live read-only validation: 294 clerk rows; `CourtClerkId` non-null/unique (no declared PK); designation ID non-null/unique (no declared PK); 156/156 non-null references matched; LEFT OUTER JOIN returns 294 rows | Approved many-to-one LEFT OUTER JOIN; nullable designation references preserved |
| `Cases.CourtId -> Courts.CourtId` | Only 4 distinct IDs matched from 94 case values | Rejected; do not join |
| `Cases.CustomerId -> tbl_customers.customerid` | 46,742/51,065 matched; 4,323 unmatched | Candidate only; customer privacy/identity gate applies |
| `Cases.ReferenceNo -> tbl_customers.referenceno` | Weak match coverage and duplicate references | Rejected as a unique identity join |
| `MultiOfcCases` declared FKs to `Cases` and `OfficeAddress` | Declared/validated constraints in supplied export; live pair/cardinality evidence incomplete | Structurally supported, not search-enabled |
| `PartyOfficeInstructions.OfficeAddressId -> OfficeAddress.OfficeAddressId` | Declared/validated constraint in supplied export | Relationship exists; instruction text requires data-owner review |
| CIBS customer/user/operation-unit references | Aggregate validation scripts and prior outputs show candidate matches; no general search approval | Held for Phase 6 |

Only the explicitly approved Case–Advocate LEFT OUTER JOIN, Case–CaseProceeding INNER JOIN, and Court Clerk–Designation LEFT OUTER JOIN are enabled. All other relationships remain disabled. The detailed constraints and validation evidence remain in `docs/oracle-schema-review.md` and the targeted read-only validation scripts.

## Phase 1 closeout boundary

The following discovery deliverables are now consolidated:
1. Exact-name Oracle object catalog and object classifications.
2. Supplied constraint inventory and caveats.
3. Module and 23-report inventory.
4. Existing mapped entities and runtime validation baseline.
5. Candidate relationship evidence, rejected joins, and held/excluded objects.
6. Report-by-report source candidates and explicit unresolved business definitions.

The following are deliberately **not** declared complete by metadata discovery:
- Existing LMS report SQL/formulas, business predicates, output columns, and totals have not been proven equivalent for all 23 reports.
- Some candidate sources (notably reconciliation, assistant work, customer reference history, and several billing/profile reports) need confirmation from the existing LMS report implementation or an authorized business owner.
- Customer/billing/CIBS data exposure and large-table query paths require separate approval and Phase 6 controls.
- Search joins and user-facing search capabilities belong to Phases 2–7, not Phase 1.

## Final live metadata refresh — completed 2026-12-15

The read-only discovery script completed against the configured Oracle connection and reported:

| Metric | Result |
|---|---:|
| Oracle tables inspected | 112 |
| LMS modules/report profiles inventoried | 33 |
| Tables matched by at least one report profile | 59 |
| Tables with no high-signal profile match | 53 |
| Business rows or values selected | 0 |
| Aggregate scans performed | 0 |
| Search routes, field access, or LLM exposure enabled | 0 |

The scan is a metadata-only heuristic. Its 59 matches are discovery leads, not proof of report-source usage. The 53 unmatched tables are not automatically irrelevant; a source may use domain-specific names not represented by the profile terms.

Specific unresolved findings:
- **Meter Reading:** zero high-signal candidates. `TBL_METERREADING` was identified in earlier table discovery, so inspect its exact columns and naming rather than treating it as absent.
- **Billing Details:** the report profile produced weak matches only; `TBL_BILLDETAILS` remains a previously identified candidate requiring exact column/source validation.
- **Payment Details:** weak candidates; `TBL_PAYMENTDETAILS` remains a previously identified candidate requiring exact column/source validation.
- **Reference Number History, Reconcile Cases, and Assistant Work Report:** metadata matches do not establish authoritative history/reconciliation/workflow sources.
- **Advocate, case, proceedings, office, clerk and court reports:** several plausible candidates surfaced, including history, duplicate, merged, and lowercase/uppercase variants. These must not be treated as interchangeable or enabled from name similarity alone.

Phase 1 discovery inventory is closed at the metadata/catalog level. Business-rule parity, exact report SQL/output definitions, source-of-truth confirmation for unresolved reports, and sensitive-field approval remain explicit delivery gates in later phases. The Case–Advocate, Case–CaseProceeding, and Court Clerk–Designation relationships were separately validated read-only during Phase 2 and approved with their respective LEFT OUTER, INNER, and LEFT OUTER semantics. Clerk and designation IDs have live-validated uniqueness but no declared primary-key constraints.

## Phase 1 handoff to Phase 2

Phase 2 starts from the current 13 mapped entities and the relationship evidence above. It must add a generic, metadata-driven join graph and planner contract; it must not hardcode each report as a separate query implementation. Phase 1's unresolved report definitions remain explicit parity tasks for Phase 7 and module-specific implementation.
