# Oracle module field parity: Consumer and Party Offices

## Scope and evidence

This batch uses the saved Oracle dictionary export for schema owner LMS (112 tables / 1,550 columns) and the authenticated original-LMS UI-to-Oracle reconciliation captured on 2026-12-16. The export is metadata-only; it does not contain business rows.

## Consumer directory

Physical source: `TBL_CUSTOMERS`

Declared primary key: `CUSTOMERID`

The test environment contains approximately 7.4 million customer rows. Consumer search is therefore lookup-oriented; the planner must not generate an unfiltered full-directory query. Prefer exact customer ID or reference-number lookups and validate any broader filter for its execution plan.

All 19 physical columns are mapped as displayable and filterable:

| Oracle column | Logical field | Type |
|---|---|---|
| CUSTOMERID | customer_id | numeric |
| CUSTOMERNAME | consumer_name | text |
| ADDRESS | address | text |
| REFERENCENO | reference_number | text |
| SANCTIONEDLOAD | sanctioned_load | numeric |
| TARIFF | tariff | text |
| CONTACTNO | contact_no | text |
| FEEDERCODE | feeder_code | numeric |
| FEEDERNAME | feeder_name | text |
| GRIDCODE | grid_code | numeric |
| GRIDNAME | grid_name | text |
| SUBDIVCODE | subdivision_code | numeric |
| SUBDIVNAME | subdivision_name | text |
| DIVCODE | division_code | numeric |
| DIVNAME | division_name | text |
| CIRCODE | circle_code | numeric |
| CIRNAME | circle_name | text |
| REGCODE | region_code | numeric |
| REGNAME | region_name | text |

Sensitive-value boundary:
- Consumer reference numbers are replaced with request-scoped `__CONSUMER_REFERENCE_n__` placeholders before the LLM call and routed only to `consumer.reference_number` in Python.
- Explicitly labelled consumer/customer contact numbers are replaced with `__CONSUMER_PHONE_n__` and routed only to `consumer.contact_no`.
- The original values are retained only in request-scoped Python memory and restored only after Python validates placeholder placement and exact-field routing. They are used in parameterized Oracle predicates; they are not sent to the LLM.
- User-facing result values are not masked by this LLM boundary.

## Party Offices directory

Physical source: `PARTYOFFICES`

Declared primary key: `PARTYOFFICEID`; declared unique key: `SOURCEOFFICEID`.

All 9 physical columns are mapped as displayable and filterable:

| Oracle column | Logical field | Type |
|---|---|---|
| PARTYOFFICEID | party_office_id | numeric |
| PARTYOFFICENAME | name | text |
| SOURCEOFFICEID | source_office_id | numeric |
| STATUS | status | text |
| CREATED_AT | created_at | date/time |
| UPDATED_AT | updated_at | date/time |
| CIR_CODE | circle_code | text |
| DIV_CODE | division_code | text |
| SUBDIV_CODE | subdivision_code | text |

## Party Office Instructions

Physical source: `PartyOfficeInstructions`

Declared primary key: `InstructionId`

All 8 physical columns are mapped as displayable and filterable:

| Oracle column | Logical field | Type |
|---|---|---|
| InstructionId | instruction_id | numeric |
| OfficeAddressId | office_address_id | numeric |
| InstructionText | instruction_text | text |
| Status | status | numeric |
| AddedBy | added_by | numeric |
| AddedDatetime | added_datetime | date/time |
| UpdatedBy | updated_by | numeric |
| UpdatedDatetime | updated_datetime | date/time |

The original LMS Party Offices page exposes an Instructions field. The physical table has a declared FK to `OfficeAddress`, not to `PARTYOFFICES`; the implementation does not assume these are the same relationship.

## Multi Office Cases

Physical source: `MultiOfcCases`

Declared primary key: `MultiOfcCaseId`

All 3 physical columns are mapped as displayable and filterable:

| Oracle column | Logical field | Type |
|---|---|---|
| MultiOfcCaseId | multi_office_case_id | numeric |
| CaseId | case_id | numeric |
| OfficeAddressId | office_address_id | numeric |

Oracle metadata declares validated foreign keys to `Cases` and `OfficeAddress`. Both relationships remain disabled until live row-count, match-rate, duplicate-fan-out and parent-row-preservation checks pass.

## Relationships intentionally not enabled yet

Two candidate many-to-one LEFT OUTER relationships are recorded but remain unapproved:

- `Cases.CustomerId -> TBL_CUSTOMERS.CUSTOMERID`
- `Cases.PartyOfficeId -> PARTYOFFICES.PARTYOFFICEID`
- `PartyOfficeInstructions.OfficeAddressId -> OfficeAddress.OfficeAddressId` (declared validated FK, but kept disabled until live row-preservation checks)
- `MultiOfcCases.CaseId -> Cases.CaseId` and `MultiOfcCases.OfficeAddressId -> OfficeAddress.OfficeAddressId` (declared validated FKs, both kept disabled until live row-preservation checks)

A declared target key alone does not prove reference integrity. Before enabling either join, perform read-only validation of non-null counts, duplicate target keys, matched/unmatched references, duplicate fan-out, and exact parent-row preservation. Until then, Consumer and Party Offices remain independently searchable datasets; do not include their fields in case results through a guessed join.

## Verification still required

- Run the Oracle metadata validator against the live test database; the new table/column/PK checks are included in the registry validator.
- Run unit tests and Ruff locally.
- Validate exact-value consumer reference/contact filtering against the read-only Oracle test database.
- Compare Consumer and Party Offices results, fields, NULL handling, filters, sorting, pagination and export with the original LMS UI.
- Do not infer fee-bill or monthly-payment report semantics from similarly named columns; those report filters and totals need separate reconciliation.
