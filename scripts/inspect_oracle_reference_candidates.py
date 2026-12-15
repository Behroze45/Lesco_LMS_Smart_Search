"""Inspect LMS reference-data candidates using Oracle metadata only.

This command discovers exact table names, columns, declared primary keys and
foreign keys. It does not select business rows or enable any search mapping.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CANDIDATE_TABLES = (
    "NatureOfCase",
    "NatureOfDispute",
    "Circle",
    "NATUREOFCASE",
    "NATUREOFDISPUTE",
    "CIRCLE",
    "natureofcase",
    "natureofdispute",
    "circle",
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
            "ERROR: Oracle reference-candidate metadata inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    discovered = {table.name: table for table in tables}
    print("LESCO LMS reference-data candidate metadata inspection")
    print(f"Schema: {settings.oracle_schema}")
    print("Dictionary metadata only; no business rows selected.")
    print("Oracle transaction is read-only; no objects modified.")
    print(f"Candidate names checked: {len(CANDIDATE_TABLES)}")
    print(f"Tables found: {len(tables)}")

    for name in CANDIDATE_TABLES:
        table = discovered.get(name)
        if table is None:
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

    if not tables:
        print("No candidate table names were found in the configured schema.")

    print("Inspection complete. No candidate was enabled for Smart Search.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
