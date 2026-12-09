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

The current column export confirms every allowlisted physical column exists.
The manifest's logical types are aligned to the exported Oracle types:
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
- Sensitive advocate fields including CNIC, NTN, contact, email, address,
  document paths, and unverified enrollment-number aliases.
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

