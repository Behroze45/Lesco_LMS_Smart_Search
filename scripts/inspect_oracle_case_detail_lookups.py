"""Inspect Case Details lookup candidates using Oracle dictionary metadata only.

This discovers exact table/column names and declared key relationships. It
does not select business rows, infer lookup semantics, or enable search joins.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CANDIDATE_TABLES = (
    "CaseType",
    "CaseTypes",
    "CaseCategory",
    "CaseCategories",
    "Category",
    "Categories",
    "CaseStatus",
    "NatureOfCase",
    "NatureOfDispute",
    "Courts",
    "NameofCourts_Auto",
    "Offices",
    "Office",
    "Circle",
    "Division",
    "SubDivision",
    "SubDivisionMaster",
    "PartyOffice",
)


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this metadata inspection."
        )
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import (
        enable_read_only_transactions,
        inspect_oracle_schema,
    )

    try:
        enable_read_only_transactions(engine)
        tables = inspect_oracle_schema(
            engine,
            schema=settings.oracle_schema,
            table_names=CANDIDATE_TABLES,
        )
    except (SQLAlchemyError, ValueError) as error:
        print(
            "ERROR: Case Details lookup metadata inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    discovered = {table.name: table for table in tables}
    print("LESCO LMS Case Details lookup-candidate metadata inspection")
    print(f"Schema: {settings.oracle_schema}")
    print("Oracle dictionary metadata only; no business rows selected.")
    print("Read-only transaction enabled; no database objects modified.")
    print(f"Candidate names checked: {len(CANDIDATE_TABLES)}")
    print(f"Tables found: {len(tables)}")

    for name in CANDIDATE_TABLES:
        table = discovered.get(name)
        if table is None:
            continue
        print(f"\nTABLE {table.name}")
        print(f"  Primary key: {', '.join(table.primary_key) or '(no declared PK)'}")
        if table.foreign_keys:
            for _, target_table, local_columns, target_columns in table.foreign_keys:
                print(
                    "  FK: "
                    f"{', '.join(local_columns) or '?'} -> "
                    f"{target_table}.{', '.join(target_columns) or '?'}"
                )
        else:
            print("  Foreign keys: none declared")
        for column in table.columns:
            print(f"  - {column.name}: {column.data_type}")

    if not tables:
        print("No candidate lookup tables were found by these exact names.")
    print("Inspection complete. No lookup mapping or join was enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
