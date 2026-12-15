"""Compare LMS court-clerk table candidates using Oracle metadata only.

Inspects the exact-case objects TBL_CourtClerk and court_clerk. Reports
columns, data types, nullability, primary/foreign keys, unique constraints,
and indexes. Does not select business rows or modify database objects.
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

    candidates = ("TBL_CourtClerk", "court_clerk")
    schema = settings.oracle_schema

    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=schema))
        results = []
        for table_name in candidates:
            if table_name not in available:
                results.append((table_name, None))
                continue
            results.append(
                (
                    table_name,
                    {
                        "columns": inspector.get_columns(table_name, schema=schema),
                        "primary_key": inspector.get_pk_constraint(
                            table_name, schema=schema
                        ),
                        "foreign_keys": inspector.get_foreign_keys(
                            table_name, schema=schema
                        ),
                        "unique_constraints": inspector.get_unique_constraints(
                            table_name, schema=schema
                        ),
                        "indexes": inspector.get_indexes(table_name, schema=schema),
                    },
                )
            )
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: court-clerk metadata inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS court-clerk candidate metadata inspection")
    print(f"Schema: {schema}")
    print("Oracle dictionary / SQLAlchemy metadata only.")
    print("No business rows or values selected; no objects modified.")

    for table_name, metadata in results:
        print(f"\nTABLE: {schema}.{table_name}")
        if metadata is None:
            print("  NOT FOUND with this exact case-sensitive name.")
            continue

        print(f"  COLUMN COUNT: {len(metadata['columns'])}")
        print("  COLUMNS")
        for column in metadata["columns"]:
            print(
                f"    {column['name']} | {column['type']} | "
                f"nullable={column['nullable']}"
            )

        primary_key = tuple(
            metadata["primary_key"].get("constrained_columns") or ()
        )
        print(f"  PRIMARY KEY: {primary_key or '(none)'}")

        print("  FOREIGN KEYS")
        if metadata["foreign_keys"]:
            for foreign_key in metadata["foreign_keys"]:
                print(
                    f"    {tuple(foreign_key.get('constrained_columns') or ())} -> "
                    f"{foreign_key.get('referred_schema') or schema}."
                    f"{foreign_key.get('referred_table')}."
                    f"{tuple(foreign_key.get('referred_columns') or ())}"
                )
        else:
            print("    (none declared)")

        print("  UNIQUE CONSTRAINTS")
        if metadata["unique_constraints"]:
            for constraint in metadata["unique_constraints"]:
                print(
                    f"    {constraint.get('name')}: "
                    f"{tuple(constraint.get('column_names') or ())}"
                )
        else:
            print("    (none declared)")

        print("  INDEXES")
        if metadata["indexes"]:
            for index in metadata["indexes"]:
                print(
                    f"    {index.get('name')}: "
                    f"{tuple(index.get('column_names') or ())} "
                    f"unique={index.get('unique', False)}"
                )
        else:
            print("    (none visible)")

    print("\nNo search route, field mapping, or join was enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
