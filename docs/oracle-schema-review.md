# Oracle LMS schema review

## Scope

The Oracle test database metadata exports were reviewed and normalized into
`app/database/oracle_lms_schema.py`. The manifest is deliberately an
allowlist: newly discovered Oracle tables or columns do not become searchable
automatically.

## Initial reviewed entities

| Logical entity | Exact Oracle table | Internal key | Key evidence |
|---|---|---|---|
| case | `Cases` | `CaseId` | Declared primary key |
| advocate | `AdvocateInformation` | `AdvocateId` | Candidate key; no declared PK in supplied export |
| case_proceeding | `CaseProceeding` | `CaseProceedingId` | Candidate key; no declared PK in supplied export |
| direction_case | `DirectionCases` | `DirectionCaseId` | Declared primary key |

Physical names are case-sensitive in the manifest. For example, `Cases` is
not interchangeable with `CASES`, and `AdvocateInformation` is not
interchangeable with `ADVOCATE_INFORMATION`.

## Column and key verification

The runtime metadata check is authoritative for the live test database. It
identified `AdvocateInformation.CNIC` as absent, so CNIC is deliberately not
mapped until its exact physical column name is verified. The manifest's
remaining logical types are aligned to the exported Oracle types:
`NUMBER` fields are numeric, `DATE` fields are dates, and
`VARCHAR2`/`NVARCHAR2` fields are text. The runtime metadata
validator now checks these types as well as column existence and declared
primary keys; unknown or mismatched types fail closed.

Declared primary keys confirmed in the supplied constraints export:
- `Cases.CaseId`
- `DirectionCases.DirectionCaseId`

`AdvocateInformation.AdvocateId` and
`CaseProceeding.CaseProceedingId` are non-null candidate keys in the
column export, but neither has a declared primary-key constraint in the
supplied constraints export. A read-only validation run against the LMS test
database confirmed both are unique and non-null: 2,217/2,217 distinct advocate
IDs and 155,975/155,975 distinct proceeding IDs, with zero duplicate groups.
They remain classified as candidate keys in the manifest; they are not silently
relabelled as declared primary keys.

## Relationships

The following joins have been measured against test data but are not declared
foreign keys in the supplied constraints export:

- `Cases.AdvocateId -> AdvocateInformation.AdvocateId`: 21,343 matched
  non-null references out of 22,036; 693 unmatched. A fresh read-only check
  confirmed zero duplicate advocate-ID groups. Use a LEFT OUTER JOIN so cases
  without a matched advocate are not silently discarded.
- `CaseProceeding.CaseId -> Cases.CaseId`: all 155,975 proceeding rows have a
  non-null `CaseId` and matched a parent `Cases` row. The parent `Cases.CaseId`
  key is unique, so this join cannot multiply an individual proceeding row;
  the relationship is one-to-many from case to proceedings.
- Duplicate-key detail checks returned zero rows for all three candidate keys.

These relationships remain marked `production_ready=False`: the data-integrity
checks are now complete, but Oracle query execution is still disabled until the
planner, registry, prompt contract, identifier routing, and data-access adapter
are integrated and covered by tests.

## Exclusions

- Authentication/security objects, sessions, password-reset tokens, and
  personal access tokens.
- User activity/network logs.
- Customer table `TBL_CUSTOMERS` until a separate privacy and field approval.
- History, deleted-history, backup, duplicate, and staging objects.
- Sensitive advocate fields including NTN, contact, email, address, and
  document paths remain excluded from LLM planning. CNIC is not mapped because
  `AdvocateInformation.CNIC` is absent from live runtime metadata; do not infer
  or substitute a similarly named column without verification.
- Court lookup joins remain disabled because the earlier key-match check did
  not support a reliable `Cases.CourtId -> Courts.CourtId` relationship.

## Validation behavior

`validate_oracle_mappings()` checks every allowlisted table and column against
live SQLAlchemy Oracle metadata. It checks declared primary keys only where
the manifest records a declared PK. Candidate keys are not silently promoted
to primary keys. Missing tables, columns, or mismatched declared keys produce
errors; they never expand the allowlist.

## Integration status

This is a reviewed schema manifest and validation foundation, not an enabled
Oracle search adapter. The existing Smart Search planner and schema registry
still target the local development entities. Oracle query execution must remain
disabled until the planner, registry, prompt contract, identifier routing, and
data-access adapter are moved together to the Oracle mappings and covered by
integration tests. The Oracle account must also have SELECT-only grants; the
transaction-level read-only hook is defense in depth.

Chat history and query-audit SQLite stores are independent of LMS business
data and remain local by design.

## Complete declared foreign-key inventory

The supplied constraints export contains eight enabled, validated foreign-key
constraints. They are grouped below without conflating security relationships
with LMS business relationships:

| Child table.column | Parent table.column | Classification |
|---|---|---|
| `ACTIVITY_LOGS.USERID` | `USERS.ID` | Audit/security; excluded from search |
| `MODEL_HAS_PERMISSIONS.PERMISSION_ID` | `PERMISSIONS.ID` | Authorization; excluded |
| `MODEL_HAS_ROLES.ROLE_ID` | `ROLES.ID` | Authorization; excluded |
| `ROLE_HAS_PERMISSIONS.ROLE_ID` | `ROLES.ID` | Authorization; excluded |
| `ROLE_HAS_PERMISSIONS.PERMISSION_ID` | `PERMISSIONS.ID` | Authorization; excluded |
| `MultiOfcCases.CaseId` | `Cases.CaseId` | LMS business relationship; not yet enabled |
| `MultiOfcCases.OfficeAddressId` | `OfficeAddress.OfficeAddressId` | LMS business relationship; not yet enabled |
| `PartyOfficeInstructions.OfficeAddressId` | `OfficeAddress.OfficeAddressId` | LMS business relationship; not yet enabled |

All eight constraints are reported ENABLED and VALIDATED in the export.
This establishes declared referential constraints; it does not by itself
approve the child tables or their fields for general Smart Search exposure.
The three business relationships need row-count/cardinality and field-sensitivity
review before they are added to the executable search graph.

## Additional case–advocate relationship candidate

The `CounselEngagements` table contains `EngagementId`, `CaseId`,
`AdvocateId`, engagement/cancellation dates, actor identifiers, and a
cancellation reason. Its `EngagementId` is declared as the table primary key.
The supplied constraints export does not declare foreign keys from
`CounselEngagements.CaseId` or `CounselEngagements.AdvocateId`.

This table may represent case-to-advocate allocation history or engagement
records, so it must be evaluated before treating `Cases.AdvocateId` as the
only allocation relationship. It is not enabled as a search entity or join
until its row counts, nulls, unmatched references, duplicate case/advocate
pairs, cancellation semantics, and relationship cardinality have been checked.


## Review of declared multi-office and party-office relationships

The exported column inventory was checked for all three tables involved in
the remaining LMS business foreign keys. Exact Oracle object names and
column spellings are preserved.

### `MultiOfcCases`

| Column | Type | Constraint / review |
|---|---|---|
| `MultiOfcCaseId` | NUMBER | Declared primary key |
| `CaseId` | NUMBER | NOT NULL; declared FK to `Cases.CaseId` |
| `OfficeAddressId` | NUMBER | NOT NULL; declared FK to `OfficeAddress.OfficeAddressId`; flagged for review |
| `CreatedAt` | DATE | Nullable |

This is a case-to-office association table. The declared FKs support joins to
the case and office records. The export does not declare a unique constraint
on the `(CaseId, OfficeAddressId)` pair, so the mapping must not silently
deduplicate rows or assume that each case-office pair occurs only once.
No live row-count, duplicate-pair, or frequency output is present in the
supplied evidence; those metrics remain unverified.

### `OfficeAddress`

| Column | Type | Constraint / review |
|---|---|---|
| `OfficeAddressId` | NUMBER | NOT NULL; declared UNIQUE constraint, not a declared primary key |
| `OfficeName` | NVARCHAR2 | Nullable; candidate display field |
| `OfficeCode` | NUMBER | Nullable; candidate display/filter field |
| `OfficeAddress` | NVARCHAR2 | Flagged for sensitivity review; excluded |
| `OfficePhone` | NVARCHAR2 | Flagged for sensitivity review; excluded |

The constraints export reports `UQ_OfficeAddress_Id` enabled and validated.
The unique constraint establishes uniqueness of the referenced office ID,
but it must not be relabelled as a primary key. `OfficeName` and
`OfficeCode` are potential low-sensitivity fields; they are not yet approved
for exposure. The physical address and phone remain excluded.

### `PartyOfficeInstructions`

| Column | Type | Constraint / review |
|---|---|---|
| `InstructionId` | NUMBER | Declared primary key |
| `OfficeAddressId` | NUMBER | NOT NULL; declared FK to `OfficeAddress.OfficeAddressId`; flagged for review |
| `InstructionText` | NVARCHAR2 | NOT NULL; free-text content, pending data-owner review |
| `Status` | NUMBER | NOT NULL |
| `AddedBy` | NUMBER | Nullable; actor identifier, not for display |
| `AddedDatetime` | TIMESTAMP(6) | NOT NULL |
| `UpdatedBy` | NUMBER | Nullable; actor identifier, not for display |
| `UpdatedDatetime` | TIMESTAMP(6) | Nullable |

The FK supports an office-to-instructions one-to-many relationship. However,
`InstructionText` is free text and may contain internal/legal or personal
information. It must not be exposed to the LLM or returned in search results
until its content is reviewed and a field-level approval is recorded.

### Enablement decision

The three declared business FKs are structurally trustworthy according to the
validated Oracle constraints export. That is not equivalent to approval for
general search. Keep all three tables outside the executable Smart Search
allowlist for now:

- `MultiOfcCases`: relationship semantics are plausible, but live row counts
  and duplicate case-office pair behavior have not been supplied.
- `OfficeAddress`: office name/code are potential safe fields; physical
  address and phone are excluded. The internal key is protected by UNIQUE,
  not a declared PK.
- `PartyOfficeInstructions`: free-text instruction content requires
  data-owner/privacy review before exposure.

No additional Oracle query execution or production-readiness flag is enabled
by this metadata review. The existing read-only integration gate remains in
force.


## Full declared-constraint data validation

The read-only validation output supplied from the Oracle LMS test database
reports:

- All 60 declared primary-key constraints: zero rows with NULL key columns,
  zero duplicate key groups, and zero duplicate-key excess.
- All seven declared UNIQUE constraints: zero duplicate groups. The
  `PARTYOFFICES.PARTYOFFICES_SOURCEOFFICEID_UK` constraint has three rows
  with NULL values; this is permitted by Oracle UNIQUE semantics and is not a
  duplicate-key violation.
- All 286 exported NOT NULL column checks: zero NULL rows.

These checks establish that the declared constraints were satisfied by the
rows observed during the validation run. They do not establish that every
candidate join is semantically correct, nor do they approve fields for search.
The uppercase and mixed-case table names remain separate Oracle objects.

## Further core-table review: CounselEngagements

The column inventory describes `CounselEngagements` as:

| Column | Type | Nullability / review |
|---|---|---|
| `EngagementId` | NUMBER | NOT NULL; declared primary key |
| `CaseId` | NUMBER | NOT NULL; no declared FK in supplied export |
| `AdvocateId` | NUMBER | NOT NULL; no declared FK in supplied export |
| `EngagedOn` | DATE | Nullable |
| `EngagedBy` | NUMBER | Nullable; actor identifier, not for display |
| `CancelledOn` | DATE | Nullable |
| `CancelledBy` | NUMBER | Nullable; actor identifier, not for display |
| `CancelReason` | VARCHAR2 | Nullable; free text, pending sensitivity review |
| `AddedDatetime` | DATE | Nullable |

This is a credible case–advocate engagement relation and may represent
allocation history that is not captured by the single `Cases.AdvocateId`
column. It must not yet be treated as the canonical allocation source:
the supplied evidence does not include its row count, null/orphan checks,
duplicate `(CaseId, AdvocateId)` pair analysis, or cancellation lifecycle
semantics. Keep the table and its joins disabled until those data-level checks
and a business-owner interpretation are complete. Do not expose
`CancelReason` or actor identifiers by default.

The current planner, registry, and entity schemas still describe only the
development entities. No Oracle entities or relationships were enabled by
this review.


## Oracle registry foundation (metadata-only)

A separate `app/schema_registry/oracle_registry.py` now projects the reviewed
Oracle manifest into the same technology-independent registry contract used
by the application. This keeps the current development registry unchanged:
the SQLite entities remain `case`, `advocate`, and `consumer`, while the
Oracle registry describes only `case`, `advocate`, `case_proceeding`, and
`direction_case`.

Each Oracle entity carries its exact physical table name, internal key
columns, and key-evidence classification. Each logical field retains its
physical Oracle column name and independent display/filter/sort permissions.
The projected field mappings are immutable. Unknown entities and fields
continue to fail closed.

No Oracle relationships are active in this registry because none of the
currently documented relationship mappings has `production_ready=True`.
This is intentional: schema metadata can be prepared independently without
changing query execution or exposing unverified joins. The application runtime,
LLM entity contract, validator, query builder, and data-access adapter still
use the development schema; Oracle search remains disabled.


## Oracle read-only query adapter foundation

A separate `app/data_access/oracle_adapter.py` now provides a dedicated
single-entity Oracle SELECT path. It accepts an Oracle-specific request object,
not the development SQLite `SearchPlan`, and resolves entity/table/column
identifiers exclusively through `ORACLE_SCHEMA_REGISTRY`. User-provided
values are bound parameters; filter operators, field permissions, sort
directions, column counts, filter counts, IN-list sizes, text lengths, and
result limits are validated before execution.

The adapter reflects only the selected, manifest-approved table and executes
within an Oracle transaction protected by the existing
`SET TRANSACTION READ ONLY` hook. The database account must still have
SELECT-only grants; the transaction hook is defence in depth. Result columns
are limited to explicitly displayable fields. Internal fields may be used in
filters only when the manifest explicitly permits filtering.

This first adapter intentionally supports one entity per query. It does not
accept arbitrary table names, SQL fragments, or join instructions. Since no
Oracle relationship is currently marked production-ready, cross-entity joins
remain unavailable. The adapter is not wired into the application runtime,
planner, or Streamlit UI; the existing SQLite path remains unchanged. Unit
tests compile Oracle-dialect SQL and verify allowlisting, bind parameters,
filter validation, and rejection of unreviewed entities/fields. Live Oracle
execution has not yet been enabled or tested from this development environment.


## Running the live metadata gate

Before wiring Oracle into the planner, run the targeted read-only metadata
check against the configured LMS test database:

```cmd
uv run python -m scripts.validate_oracle_runtime
```

Set `DATABASE_TYPE=oracle` and the existing Oracle connection variables in
your local `.env` first. The script inspects only the four allowlisted
business tables (`Cases`, `AdvocateInformation`, `CaseProceeding`, and
`DirectionCases`). It checks exact table/column names, logical data types,
and declared primary keys. It does not select business rows or change schema
objects. Missing mappings or mismatches produce a non-zero exit status.

This is a live schema compatibility gate only; it does not enable Smart Search
queries or activate any relationship.


## Additional LMS module integration (read-only test validation)

The following modules are now included in the Oracle search registry: Court Clerk,
Court Clerk Designation, Courts, Offices, Office Address, Area of Practice,
Direction Cases, Direction Case Actions, Advocate Payments, and the AMS tariff
reference. Their directory fields remain restricted to the reviewed manifest.
An empty source table is a valid search outcome and is rendered as
`No records found.`; the application does not synthesize placeholder rows.

The Court Clerk to Designation LEFT OUTER JOIN is supported by live test data:
294 clerk rows are preserved and all 156 non-null designation references match.
Courts, Offices, and OfficeAddress each have a non-null, unique candidate key
in the supplied read-only validation; these are not relabelled as declared
primary keys and no joins between these three directories are inferred.

The following additional LEFT OUTER JOIN paths are enabled using unique target
keys (declared primary keys where available, otherwise the read-only validated
candidate keys): DirectionCases to Courts, Offices, and Cases; DirectionCaseActions
to DirectionCases and Offices; and AdvocatePayments to AdvocateInformation and
Cases. The three source tables DirectionCases, DirectionCaseActions, and
AdvocatePayments currently contain zero rows. Therefore their live reference
match rates are unknown, not assumed to be 100%. LEFT OUTER JOIN semantics
preserve source rows and leave unmatched target fields NULL if data is later
populated. Re-run the aggregate validators after those modules receive data.

The AMS tariff table `AMS.TBL_MD_TARIFFS` has 62 rows and a unique, non-null
`TRF_CODE`. The registry includes tariff ID, abbreviation, description, and
the general/industrial meter category codes. Category codes are treated as
text so leading zeroes such as `000` are preserved. Runtime Oracle metadata
validation remains the final check of the physical column types.
