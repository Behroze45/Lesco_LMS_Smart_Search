"""Inspect billing-source population using aggregate counts only.

This script reports table row counts and NULL/non-NULL populations for selected
billing, customer, case and operation-unit columns. It never displays business
values, and it does not enable search mappings or joins.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

TABLE_COLUMNS = {
    "query_file_information": (
        "case_id",
        "reference_no",
        "amount",
        "token_no_of_haff_payment",
        "date_of_haff_payment",
        "c_50_payment",
        "token_no_of_full_payment",
        "date_of_full_payment",
        "c_100_payment",
        "token_no_of_special_payment",
        "date_of_special_payment",
        "special_payment",
        "payment",
    ),
    "tbl_customers": ("customerid", "referenceno"),
    "Cases": ("CaseId", "CustomerId", "ReferenceNo"),
    "tbl_md_operationunits": ("ou_id", "ou_billcyc_id_ref"),
    "operation_units": ("ou_id", "ou_billcyc_id_ref"),
    "tbl_cibs_deferments": ("doc_id", "ou_id", "billcyc_id"),
    "tbl_cibs_defer_withdrawals": ("doc_id", "parent_doc_id", "billcyc_id"),
}


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this inspection."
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
        missing_tables = sorted(set(TABLE_COLUMNS) - available)
        if missing_tables:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing_tables:
                print(f"  - {name}")
            return 1

        available_columns = {
            name: {
                column["name"]
                for column in inspector.get_columns(
                    name, schema=settings.oracle_schema
                )
            }
            for name in TABLE_COLUMNS
        }
        missing_columns = {
            name: sorted(set(columns) - available_columns[name])
            for name, columns in TABLE_COLUMNS.items()
            if set(columns) - available_columns[name]
        }
        if missing_columns:
            print("REVIEW REQUIRED: Expected columns were not found.")
            for name, columns in missing_columns.items():
                print(f"  {name}: missing {', '.join(columns)}")
            return 1

        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            tables = {
                name: Table(
                    name,
                    metadata,
                    schema=settings.oracle_schema,
                    autoload_with=connection,
                )
                for name in TABLE_COLUMNS
            }
            results = {}
            for name, columns in TABLE_COLUMNS.items():
                table = tables[name]
                row_count = _count(
                    connection, select(func.count()).select_from(table)
                )
                populations = {}
                for column_name in columns:
                    column = table.c[column_name]
                    non_null = _count(
                        connection,
                        select(func.count())
                        .select_from(table)
                        .where(column.is_not(None)),
                    )
                    populations[column_name] = (
                        non_null,
                        row_count - non_null,
                    )
                results[name] = (row_count, populations)
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Billing-source population inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS billing-source population inspection")
    print("Aggregate counts only; no business values are displayed.")
    for name, (row_count, populations) in results.items():
        print(f"\nTABLE: {name} | rows={row_count:,}")
        for column_name, (non_null, nulls) in populations.items():
            print(
                f"  {column_name}: non-null={non_null:,}, null={nulls:,}"
            )

    print("\nRead-only transaction guard was enabled; no writes were attempted.")
    print(
        "Population evidence only; no search mappings, user field access, "
        "LLM exposure, or joins were enabled."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
