"""Inspect exact billing/report source metadata without reading business rows."""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

TABLES = (
    "query_file_information",
    "operation_units",
    "tbl_md_operationunits",
    "Cases_History",
    "cases_history",
    "Cases",
    "cases",
    "CaseProceeding",
    "case_proceeding",
)


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this metadata inspection."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine

    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=settings.oracle_schema))
        found = [name for name in TABLES if name in available]
        missing = [name for name in TABLES if name not in available]
        metadata = {}
        for name in found:
            columns = inspector.get_columns(name, schema=settings.oracle_schema)
            pk = inspector.get_pk_constraint(
                name, schema=settings.oracle_schema
            ).get("constrained_columns") or ()
            fks = inspector.get_foreign_keys(
                name, schema=settings.oracle_schema
            )
            metadata[name] = (columns, tuple(pk), fks)
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Billing/report metadata inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS billing / report source metadata")
    print("Metadata only; no business rows or values selected.")
    print(f"Tables found: {len(found)} / {len(TABLES)}")
    for name in found:
        columns, pk, fks = metadata[name]
        print(f"\\nTABLE: {name} | column_count={len(columns)}")
        print(f"  PRIMARY KEY: {pk or '(none)'}")
        for column in columns:
            print(
                f"  COLUMN {column['name']} | {column['type']} | "
                f"nullable={column['nullable']}"
            )
        if not fks:
            print("  FOREIGN KEYS: (none declared)")
        for fk in fks:
            print(
                "  FOREIGN KEY: "
                f"{tuple(fk.get('constrained_columns') or ())} -> "
                f"{fk.get('referred_table')}."
                f"{tuple(fk.get('referred_columns') or ())}"
            )
    if missing:
        print(f"\\nTABLES NOT FOUND: {', '.join(missing)}")
    print("No search routes, fields, or joins were enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
