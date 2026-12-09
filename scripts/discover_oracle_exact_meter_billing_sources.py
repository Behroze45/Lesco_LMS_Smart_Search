"""Discover exact Oracle meter, reading and billing metadata candidates.

This is a metadata-only scan of Oracle table and column names. It does not
select business rows, inspect customer values, or enable search mappings.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

STRONG_COLUMN_TERMS = (
    "METER",
    "MTRNO",
    "MTR_NO",
    "READING",
    "PREVREAD",
    "PREV_READ",
    "PREVIOUSREAD",
    "PREVIOUS_READ",
    "CURRENTREAD",
    "CURRENT_READ",
    "CURRREAD",
    "CURR_READ",
    "READDATE",
    "READ_DATE",
    "READINGDATE",
    "READING_DATE",
    "KWH",
    "KVARH",
    "CONSUMPTION",
    "UNITS_CONSUMED",
    "BILLNO",
    "BILL_NO",
    "BILLNUMBER",
    "BILL_NUMBER",
    "BILLMONTH",
    "BILL_MONTH",
    "BILLYEAR",
    "BILL_YEAR",
    "BILLCYCLE",
    "BILL_CYCLE",
    "BILLCYC",
    "BILL_CYC",
    "BILLAMOUNT",
    "BILL_AMOUNT",
    "NETBILL",
    "NET_BILL",
    "DUEDATE",
    "DUE_DATE",
    "ISSUEDATE",
    "ISSUE_DATE",
    "BILLDATE",
    "BILL_DATE",
    "PAYMENTDATE",
    "PAYMENT_DATE",
    "PAYMENTAMOUNT",
    "PAYMENT_AMOUNT",
    "PAIDAMOUNT",
    "PAID_AMOUNT",
    "ARREARS",
    "ARREAR",
    "TARIFF",
    "METERNO",
    "METER_NO",
    "METER_NUMBER",
    "METER_SERIAL",
)

STRONG_TABLE_TERMS = (
    "METER",
    "READING",
    "BILL",
    "BILLING",
    "CONSUMPTION",
    "METERING",
    "PAYMENT",
    "LEDGER",
    "TARIFF",
    "BILLCYCLE",
    "BILL_CYCLE",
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
                    for term in STRONG_COLUMN_TERMS
                )
            ]
            table_match = any(
                term in table_name.upper() for term in STRONG_TABLE_TERMS
            )
            if matching_columns or table_match:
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
            "FAILED: Exact meter / billing metadata discovery failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS exact meter / reading / billing metadata discovery")
    print("Metadata only; no business rows, values, or aggregate scans.")
    print(f"Oracle tables inspected: {len(table_names)}")
    print(f"Strong candidate tables: {len(matches)}")
    for table_name, column_count, primary_key, columns in matches:
        print(f"\nTABLE: {table_name} | columns={column_count}")
        print(f"  PRIMARY KEY: {primary_key or '(none)'}")
        if not columns:
            print("  MATCH: table name only")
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
