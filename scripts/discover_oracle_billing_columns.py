"""Discover consumer, billing, meter and payment Oracle objects by metadata only.

Scans exact table and column names. It never selects business rows or values.
This is discovery evidence only and does not enable search mappings or joins.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

NAME_TERMS = (
    "CUSTOMER", "CUST", "BILL", "METER", "PAYMENT", "READING",
    "REFERENCE", "REFNO", "ACCOUNT", "CONSUMPTION", "TARIFF",
    "DEFER", "CIBS", "COLLECTION", "LEDGER", "INSTALLMENT",
    "DEMAND", "UNIT", "ARREAR", "AMOUNT", "DUE", "ADJUST",
    "HISTORY", "CYCLE", "CYCLEID",
)


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this metadata discovery."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine

    try:
        inspector = inspect(engine)
        table_names = sorted(
            inspector.get_table_names(schema=settings.oracle_schema)
        )
        matches = []
        for table_name in table_names:
            columns = inspector.get_columns(
                table_name, schema=settings.oracle_schema
            )
            matching_columns = [
                column
                for column in columns
                if any(
                    term in column["name"].upper()
                    for term in NAME_TERMS
                )
            ]
            matching_name = any(
                term in table_name.upper() for term in NAME_TERMS
            )
            if matching_name or matching_columns:
                pk = tuple(
                    inspector.get_pk_constraint(
                        table_name, schema=settings.oracle_schema
                    ).get("constrained_columns")
                    or ()
                )
                matches.append((table_name, matching_columns, pk, len(columns)))
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Consumer / Billing metadata discovery failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Consumer / Billing metadata discovery")
    print("Metadata only; no business rows, values, or aggregate scans.")
    print(f"Oracle tables inspected: {len(table_names)}")
    print(f"Tables matching names or columns: {len(matches)}")
    for table_name, columns, pk, column_count in matches:
        print(f"\\nTABLE: {table_name} | columns={column_count}")
        print(f"  PRIMARY KEY: {pk or '(none)'}")
        if columns:
            for column in columns:
                print(
                    f"  MATCHING COLUMN: {column['name']} | "
                    f"{column['type']} | nullable={column['nullable']}"
                )
        else:
            print("  MATCHING COLUMN: (table name only)")
    print("No business values or personal data were selected.")
    print("No search routes, fields, or joins were enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
