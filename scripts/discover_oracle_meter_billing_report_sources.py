"""Discover LMS meter, billing and report source objects from Oracle metadata only.

Inspects table and column names, declared primary keys, and column types.
It never selects business rows or values and does not enable search mappings.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

TABLE_TERMS = (
    "BILL", "METER", "READING", "CONSUMPTION", "CYCLE", "TARIFF",
    "PAYMENT", "CUSTOMER", "ACCOUNT", "REFERENCE", "ARREAR", "LEDGER",
    "INSTALLMENT", "DEFER", "COLLECTION", "DEMAND", "ADJUST",
)

COLUMN_TERMS = (
    "METER", "READING", "READ", "CONSUMPTION", "UNITS", "UNIT",
    "BILL", "BILLING", "BILLCYC", "CYCLE", "TARIFF", "PAYMENT",
    "PAID", "AMOUNT", "ARREAR", "BALANCE", "DUE", "DEMAND",
    "REFERENCE", "REFERENCENO", "REFNO", "CUSTOMER", "CUST",
    "ACCOUNT", "SANCTIONED", "LOAD", "FEEDER", "GRID", "SUBDIV",
    "DIVISION", "CIRCLE", "REGION", "CONNECTION", "INSTALL",
    "ISSUE", "GENERAT", "DISPATCH", "COLLECT", "ADJUST", "DEFER",
    "WITHDRAW", "PREVIOUS", "PRESENT", "CURRENT", "MONTH", "YEAR",
    "PERIOD", "DATE", "STATUS", "RATE", "TAX", "GST", "FPA",
    "TVF", "NEPRA", "MCO", "METERNO", "SERIAL",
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
                    for term in COLUMN_TERMS
                )
            ]
            matching_table = any(
                term in table_name.upper() for term in TABLE_TERMS
            )
            if matching_table or matching_columns:
                primary_key = tuple(
                    inspector.get_pk_constraint(
                        table_name, schema=settings.oracle_schema
                    ).get("constrained_columns")
                    or ()
                )
                matches.append(
                    (table_name, len(columns), primary_key, matching_columns)
                )
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Meter / billing metadata discovery failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS meter / billing / report-source metadata discovery")
    print("Metadata only; no business rows, values, or aggregate scans.")
    print(f"Oracle tables inspected: {len(table_names)}")
    print(f"Matching tables: {len(matches)}")
    for table_name, column_count, primary_key, columns in matches:
        print(f"\nTABLE: {table_name} | columns={column_count}")
        print(f"  PRIMARY KEY: {primary_key or '(none)'}")
        if not columns:
            print("  MATCHING COLUMNS: (table name only)")
            continue
        for column in columns:
            print(
                f"  COLUMN: {column['name']} | {column['type']} | "
                f"nullable={column['nullable']}"
            )

    print("\nNo business values or personal data were selected.")
    print("No search routes, fields, or joins were enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
