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
supplied constraints export. Their uniqueness must be established against
live test data before either is used as a stable row identity.

## Relationships

The following joins have been measured against test data but are not declared
foreign keys in the supplied constraints export:

- `Cases.AdvocateId -> AdvocateInformation.AdvocateId`: 21,343 matched
  non-null references out of 22,036; 693 unmatched. Use a LEFT OUTER JOIN so
  cases without a matched advocate are not silently discarded.
- `CaseProceeding.CaseId -> Cases.CaseId`: 155,975 proceeding rows matched
  against 155,975 case rows in the earlier validation.

These relationships are marked `production_ready=False`. Before enabling
query execution, revalidate them against the currently accessible Oracle test
database and confirm key uniqueness, null behavior, and row multiplication.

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
