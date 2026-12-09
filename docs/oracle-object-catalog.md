# Oracle LMS Test DB — Complete Object Catalog

## Coverage

Metadata review covers 102 distinct Oracle table objects and 1,333 columns. Exact Oracle object spelling/case is preserved: `Cases` and `CASES`, for example, are separate objects and must not be merged.

The supplied constraints export contains rows for 87 objects; 15 objects have no constraint rows in that export. This does not prove that Oracle has no constraints on those objects.

This catalog is a metadata classification, not blanket approval to expose every table to Smart Search. The Oracle search adapter remains disabled until mappings, relationships, field permissions, and query execution are validated.

## Object inventory

### Core LMS transactional candidates (13)

`AdvocateInformation`, `AdvocatePayments`, `CASES`, `CaseAttachments`, `CaseProceeding`, `Cases`, `CounselEngagements`, `DirectionCaseActions`, `DirectionCases`, `MultiOfcCases`, `PARTYOFFICES`, `PartyOfficeInstructions`, `TBL_CUSTOMERS`.

These require individual key, row-count, relationship, semantic, and field-sensitivity review. `TBL_CUSTOMERS` is held for privacy/data-owner approval. `CASES` is a separate uppercase object and must not be assumed equivalent to `Cases`.

### History, backup, duplicate, deleted, staging or snapshot objects (15)

`ADVOCATEINFORMATION_BKP`, `ADVOCATEINFORMATION_DUPLICATE`, `ADVOCATEINFORMATION_NEW`, `ADVOCATE_INFORMATION_HISTORY`, `AdvocateInformation_History`, `CASEPROCEEDING_DEL_HISTORY`, `CASES_DEL_HISTORY`, `CASES_HISTORY`, `CASES_PRINTDATEISSUE`, `CASES_PRINTDT`, `CASE_PROCEEDING_HISTORY`, `CaseProceeding_History`, `Cases_History`, `TBL_CUSTOMER_OLD`, `TBL_CUSTOMER_STAGE`.

Excluded from current-record search unless a separately approved historical/staging use case is defined.

### Authentication, authorization, session and audit objects (15)

`ACTIVITY_LOGS`, `MENU_ROLE`, `MODEL_HAS_PERMISSIONS`, `MODEL_HAS_ROLES`, `Menu_Role`, `PASSWORD_RESET_TOKENS`, `PERMISSIONS`, `PERSONAL_ACCESS_TOKENS`, `ROLES`, `ROLE_HAS_PERMISSIONS`, `SESSIONS`, `TBL_CIBS_USERS`, `USERROLE`, `USERS`, `Users`.

Excluded from general search. Passwords, tokens, sessions, authorization records, and audit/network data are security boundaries.

### Operational infrastructure, queues, cache and migration objects (7)

`CACHE`, `CACHE_LOCKS`, `DB_NAME`, `FAILED_JOBS`, `JOBS`, `JOB_BATCHES`, `MIGRATIONS`.

Infrastructure objects, not general LMS business-search entities.

### Customer, billing and external integration objects (6)

`CUSTOMERS`, `OPERATION_UNITS`, `TBL_CIBS_DEFERMENTS`, `TBL_CIBS_DEFER_SYNC`, `TBL_CIBS_DEFER_WITHDRAWALS`, `TBL_MD_OPERATIONUNITS`.

Hold for data-owner, privacy, and purpose review. Do not expose by default.

### Reference, lookup, organizational and supporting objects (46)

`ADVOCATE_INFORMATION`, `AREA_OF_PRACTICE`, `AreaOfPractice`, `CASE_PROCEEDING`, `CASE_STATUS`, `CIRCLE`, `COURTS`, `COURT_CLERK`, `COURT_CLERK_DESIGNATION`, `CaseApproval`, `CaseStatus`, `Circle`, `Courts`, `DECISIONS`, `DESIGNATION`, `DISTRICT_INFORMATION`, `DOCUMENTS`, `DOCUMENTSOLD`, `DOCUMENT_TYPE`, `Decisions`, `Designation`, `DistrictInformation`, `DocumentType`, `Documents`, `LmsNotifications`, `MENU`, `Menu`, `NAMEOF_COURTS_AUTO`, `NATURE_OF_CASE`, `NATURE_OF_DISPUTE`, `NameofCourts_Auto`, `NatureOfCase`, `NatureOfDispute`, `OFFICES`, `OFFICE_ADDRESS`, `OFFICE_HIERARCHY`, `OfficeAddress`, `OfficeHierarchy`, `Offices`, `QUERY_FILE_INFORMATION`, `SUBDIV_HIERARCHY`, `TBL_CourtClerk`, `TBL_CourtClerkDesignation`, `TBL_PARTIESINFO`, `TBL_SUBDIV_HIERARCHY`, `UnattendedReminderLog`.

These are potential supporting entities. Map only after their purpose, key semantics, data sensitivity, and parent/child relationships are verified.

## Live data validations completed

- `Cases.CaseId`: 51,065 rows; all non-null and distinct; zero duplicate excess.
- `AdvocateInformation.AdvocateId`: 2,217 rows; all non-null and distinct; zero duplicate excess.
- `CaseProceeding.CaseProceedingId`: 155,975 rows; all non-null and distinct; zero duplicate excess.
- `Cases.AdvocateId -> AdvocateInformation.AdvocateId`: 21,343 of 22,036 non-null references matched; 693 unmatched. Preserve cases with a LEFT OUTER JOIN.
- `CaseProceeding.CaseId -> Cases.CaseId`: all 155,975 references were non-null and matched.

The first ten SELECT-only checks in `scripts/oracle_validate_candidate_keys.sql` record these completed validations. The script has now been expanded with further candidate-key checks for nine additional core objects and coverage checks for declared foreign keys involving `MultiOfcCases` and `PartyOfficeInstructions`.

## Security and enablement rules

- Only explicit allowlisted columns can be exposed. Metadata discovery must never auto-enable a table or field.
- CNIC, NTN, contact details, email, addresses, credentials, tokens, document paths, and customer identity/billing fields remain excluded unless separately approved.
- Similar names are not proof of equivalent tables or valid joins.
- Only declared or data-validated relationships may be used by the query planner.
- Keep LMS business data in Oracle; local SQLite remains reserved for the separate temporary chat/session and query-audit stores.
