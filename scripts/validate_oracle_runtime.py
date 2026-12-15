"""Validate reviewed LMS and AMS Oracle mappings against the test database.

This command reads Oracle dictionary metadata only; it does not read business
rows, create or alter objects, or execute Smart Search queries.
"""
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before running "
            "this metadata validation."
        )
        return 2

    from app.database.connection import engine
    from app.database.oracle_lms_schema import (
        ORACLE_ENTITIES,
        validate_oracle_mappings,
    )
    from app.database.oracle_metadata import inspect_oracle_schema

    try:
        lms_tables = inspect_oracle_schema(
            engine,
            schema=settings.oracle_schema,
            table_names=tuple(
                entity.table for entity in ORACLE_ENTITIES.values()
                if entity.schema is None
            ),
        )
        ams_tables = inspect_oracle_schema(
            engine,
            schema="AMS",
            table_names=tuple(
                entity.table for entity in ORACLE_ENTITIES.values()
                if entity.schema == "AMS"
            ),
        )
        tables = (*lms_tables, *ams_tables)
        errors = validate_oracle_mappings(tables)
    except SQLAlchemyError as error:
        print(
            "ERROR: Oracle metadata inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS / AMS Oracle mapping validation")
    print(f"Mapped entities expected: {len(ORACLE_ENTITIES)}")
    print(f"Mapped tables inspected: {len(tables)}")
    for entity in ORACLE_ENTITIES.values():
        present = any(table.name == entity.table for table in tables)
        qualified_name = (
            f"{entity.schema}.{entity.table}" if entity.schema else entity.table
        )
        print(f"  {'OK' if present else 'MISSING'}  {qualified_name}")

    if errors:
        print(f"FAILED: {len(errors)} mapping issue(s) found.")
        for error in errors:
            print(f"  - {error}")
        return 1

    print("PASS: all reviewed table, column, data-type and declared-PK mappings match.")
    print("No business rows were selected or modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
