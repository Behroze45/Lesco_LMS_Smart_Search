"""Validate reviewed LMS and AMS Oracle mappings against the test database.

LMS tables are inspected through SQLAlchemy reflection. The AMS tariff table
is inspected through Oracle's ALL_* dictionary views because cross-schema
reflection is not exposed consistently to the LMS account. This command reads
metadata only; it does not read business rows, create or alter objects, or
execute Smart Search queries.
"""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def _inspect_ams_tariff(connection):
    """Build the reviewed AMS table metadata from Oracle dictionary views."""
    from app.database.oracle_metadata import OracleColumn, OracleTable

    parameters = {"owner": "AMS", "table_name": "TBL_MD_TARIFFS"}
    column_rows = connection.execute(
        text(
            """
            SELECT COLUMN_NAME, DATA_TYPE, NULLABLE
            FROM ALL_TAB_COLUMNS
            WHERE OWNER = :owner AND TABLE_NAME = :table_name
            ORDER BY COLUMN_ID
            """
        ),
        parameters,
    ).all()

    if not column_rows:
        return None

    pk_rows = connection.execute(
        text(
            """
            SELECT cols.COLUMN_NAME
            FROM ALL_CONSTRAINTS cons
            JOIN ALL_CONS_COLUMNS cols
              ON cols.OWNER = cons.OWNER
             AND cols.CONSTRAINT_NAME = cons.CONSTRAINT_NAME
             AND cols.TABLE_NAME = cons.TABLE_NAME
            WHERE cons.OWNER = :owner
              AND cons.TABLE_NAME = :table_name
              AND cons.CONSTRAINT_TYPE = 'P'
            ORDER BY cols.POSITION
            """
        ),
        parameters,
    ).all()

    return OracleTable(
        name="TBL_MD_TARIFFS",
        columns=tuple(
            OracleColumn(
                name=row[0],
                data_type=str(row[1]),
                nullable=row[2] == "Y",
            )
            for row in column_rows
        ),
        primary_key=tuple(row[0] for row in pk_rows),
        foreign_keys=(),
    )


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
    from app.database.oracle_metadata import (
        enable_read_only_transactions,
        inspect_oracle_schema,
    )

    try:
        enable_read_only_transactions(engine)
        lms_tables = inspect_oracle_schema(
            engine,
            schema=settings.oracle_schema,
            table_names=tuple(
                entity.table
                for entity in ORACLE_ENTITIES.values()
                if entity.schema is None
            ),
        )
        with engine.connect() as connection:
            ams_tariff = _inspect_ams_tariff(connection)

        tables = (*lms_tables, *((ams_tariff,) if ams_tariff else ()))
        errors = list(validate_oracle_mappings(tables))
        if ams_tariff is None:
            errors.append("Missing mapped table: AMS.TBL_MD_TARIFFS")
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
        present = (
            any(table.name == entity.table for table in tables)
            or (
                len([
                    table for table in tables
                    if table.name == table.name.lower()
                    and table.name.casefold() == entity.table.casefold()
                ]) == 1
            )
        )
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
