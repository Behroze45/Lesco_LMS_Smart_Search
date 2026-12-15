"""Inspect exact Oracle billing/meter candidate schemas and row counts.

This is a read-only discovery step. It prints column metadata, declared keys,
and aggregate row counts only; it never selects business values or enables
search routes, joins, field permissions, or LLM exposure.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CANDIDATE_TABLES = (
    "Cases",
    "CasesMerged",
    "tbl_fir_detection",
    "tbl_customers",
    "tbl_customer_stage",
    "tbl_customer_old",
    "query_file_information",
    "tbl_cibs_deferments",
    "tbl_cibs_defer_withdrawals",
    "tbl_md_operationunits",
    "operation_units",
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
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        inspector = inspect(engine)
        available = set(
            inspector.get_table_names(schema=settings.oracle_schema)
        )
        missing = sorted(set(CANDIDATE_TABLES) - available)
        if missing:
            print("REVIEW REQUIRED: Candidate table(s) not found by exact name:")
            for name in missing:
                print(f"  {name}")

        selected = [name for name in CANDIDATE_TABLES if name in available]
        metadata = MetaData()
        enable_read_only_transactions(engine)
        with engine.connect() as connection, connection.begin():
            tables = {
                name: Table(
                    name,
                    metadata,
                    schema=settings.oracle_schema,
                    autoload_with=connection,
                )
                for name in selected
            }
            row_counts = {
                name: int(
                    connection.execute(
                        select(func.count()).select_from(tables[name])
                    ).scalar_one()
                    or 0
                )
                for name in selected
            }
            table_details = {}
            for name in selected:
                columns = inspector.get_columns(
                    name, schema=settings.oracle_schema
                )
                primary_key = tuple(
                    inspector.get_pk_constraint(
                        name, schema=settings.oracle_schema
                    ).get("constrained_columns")
                    or ()
                )
                foreign_keys = inspector.get_foreign_keys(
                    name, schema=settings.oracle_schema
                )
                table_details[name] = (
                    columns,
                    primary_key,
                    foreign_keys,
                )

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Billing/meter candidate inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS billing/meter candidate schema inspection")
    print("Exact Oracle objects; metadata and aggregate row counts only.")
    print(f"Candidate tables requested: {len(CANDIDATE_TABLES)}")
    print(f"Candidate tables found: {len(selected)}")
    print("No business values were selected or displayed.")

    for name in selected:
        columns, primary_key, foreign_keys = table_details[name]
        print(f"\nTABLE: {name}")
        print(f"  Rows: {row_counts[name]:,}")
        print(f"  Declared PK: {primary_key or '(none)'}")
        print(f"  Declared FK constraints: {len(foreign_keys)}")
        for column in columns:
            nullable = "NULL" if column.get("nullable", True) else "NOT NULL"
            print(
                f"  {column['name']} | type={column['type']} | {nullable}"
            )
        for foreign_key in foreign_keys:
            constrained = tuple(foreign_key.get("constrained_columns") or ())
            referred_table = foreign_key.get("referred_table") or "(unknown)"
            referred = tuple(foreign_key.get("referred_columns") or ())
            print(
                f"  FK: {constrained} -> {referred_table}.{referred}"
            )

    print("\nRead-only transaction guard was enabled; no writes were attempted.")
    print(
        "Inspection only; candidate tables and columns are not approved "
        "report sources or search permissions."
    )
    return 0 if not missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
