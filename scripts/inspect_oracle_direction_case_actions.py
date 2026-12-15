"""Inspect DirectionCaseActions Oracle metadata without reading business rows.

Prints the complete column/type/nullability inventory, declared primary key,
foreign keys, and indexes for the exact LMS table. Does not enable search.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this metadata inspection."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine

    table_name = "DirectionCaseActions"
    schema = settings.oracle_schema

    try:
        inspector = inspect(engine)
        table_names = inspector.get_table_names(schema=schema)
        if table_name not in table_names:
            print(
                f"ERROR: {schema}.{table_name} was not found with exact "
                "case-sensitive spelling."
            )
            return 1

        columns = inspector.get_columns(table_name, schema=schema)
        primary_key = inspector.get_pk_constraint(table_name, schema=schema)
        foreign_keys = inspector.get_foreign_keys(table_name, schema=schema)
        indexes = inspector.get_indexes(table_name, schema=schema)
        unique_constraints = inspector.get_unique_constraints(
            table_name, schema=schema
        )
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: DirectionCaseActions metadata inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS DirectionCaseActions metadata inspection")
    print(f"Table: {schema}.{table_name}")
    print("Oracle dictionary / SQLAlchemy metadata only.")
    print("No business rows or values selected; no objects modified.")
    print(f"Column count: {len(columns)}")
    print("\nCOLUMNS")
    for column in columns:
        print(
            f"  {column['name']} | {column['type']} | "
            f"nullable={column['nullable']}"
        )

    print("\nPRIMARY KEY")
    print(f"  {tuple(primary_key.get('constrained_columns') or ()) or '(none)'}")

    print("\nFOREIGN KEYS")
    if foreign_keys:
        for foreign_key in foreign_keys:
            print(
                f"  {tuple(foreign_key.get('constrained_columns') or ())} -> "
                f"{foreign_key.get('referred_schema') or schema}."
                f"{foreign_key.get('referred_table')}."
                f"{tuple(foreign_key.get('referred_columns') or ())}"
            )
    else:
        print("  (none declared)")

    print("\nUNIQUE CONSTRAINTS")
    if unique_constraints:
        for constraint in unique_constraints:
            print(
                f"  {constraint.get('name')}: "
                f"{tuple(constraint.get('column_names') or ())}"
            )
    else:
        print("  (none declared)")

    print("\nINDEXES")
    if indexes:
        for index in indexes:
            print(
                f"  {index.get('name')}: "
                f"{tuple(index.get('column_names') or ())} "
                f"unique={index.get('unique', False)}"
            )
    else:
        print("  (none visible)")

    print("\nNo search route, field mapping, or join was enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
