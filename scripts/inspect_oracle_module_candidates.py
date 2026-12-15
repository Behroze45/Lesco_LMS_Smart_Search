""""Inspect candidate LMS module tables using Oracle dictionary metadata only.

This discovery command does not select business rows, create/alter objects, or
enable any table for Smart Search. Every candidate still requires review.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

# Candidates are drawn from the LMS menu and the existing schema inventory.
# Names preserve Oracle's exact quoted/mixed-case spelling. Similar names are
# intentionally inspected separately because Oracle treats quoted names as
# distinct objects.
CANDIDATE_TABLES = (
    "AdvocatePayments",
    "CounselEngagements",
    "AreaOfPractice",
    "area_of_practice",
    "DirectionCaseActions",
    "PartyOfficeInstructions",
    "PARTYOFFICES",
    "COURT_CLERK",
    "COURT_CLERK_DESIGNATION",
    "TBL_CourtClerk",
    "TBL_CourtClerkDesignation",
    "CaseAttachments",
    "CaseApproval",
    "DECISIONS",
    "Decisions",
    "CASE_STATUS",
    "CaseStatus",
    "NatureOfCase",
    "NatureOfDispute",
    "COURTS",
    "OFFICES",
    "TBL_CIBS_DEFERMENTS",
    "TBL_CIBS_DEFER_WITHDRAWALS",
    "TBL_CUSTOMERS",
    "CUSTOMERS",
    "TBL_PARTIESINFO",
    "OfficeAddress",
    "MultiOfcCases",
    "Documents",
    "DOCUMENTS",
    "Courts",
    "NameofCourts_Auto",
    "Offices",
)


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before running "
            "this metadata inspection."
        )
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import inspect_oracle_schema

    try:
        tables = inspect_oracle_schema(
            engine,
            schema=settings.oracle_schema,
            table_names=CANDIDATE_TABLES,
        )
    except SQLAlchemyError as error:
        print(
            "ERROR: Oracle metadata inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    discovered = {table.name: table for table in tables}
    print("LESCO LMS candidate-module metadata inspection")
    print("Metadata only: no business rows selected; no objects modified.")
    print(f"Candidate table names: {len(CANDIDATE_TABLES)}")
    print(f"Tables found: {len(tables)}")

    for name in CANDIDATE_TABLES:
        table = discovered.get(name)
        if table is None:
            print(f"\nMISSING  {name}")
            continue

        primary_key = ", ".join(table.primary_key) or "(no declared PK)"
        print(f"\nTABLE  {table.name}")
        print(f"  Columns: {len(table.columns)}")
        print(f"  Primary key: {primary_key}")
        if table.foreign_keys:
            for _, target_table, local_columns, target_columns in table.foreign_keys:
                local = ", ".join(local_columns) or "?"
                target = ", ".join(target_columns) or "?"
                print(f"  FK: {local} -> {target_table}.{target}")
        else:
            print("  Foreign keys: none declared")

        for column in table.columns:
            print(f"  - {column.name}: {column.data_type}")

    print("\nInspection complete. No table has been enabled for Smart Search.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
