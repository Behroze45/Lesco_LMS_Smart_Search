"""Discover broad Oracle billing and meter-reading column candidates.

This is a metadata-only scan. It does not select business rows, execute
aggregate queries, print business values, enable search routes, or approve joins.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

DOMAIN_TERMS = (
    "METER",
    "METERNO",
    "METERNUM",
    "METER_NUMBER",
    "MTR",
    "MTRNO",
    "MRNO",
    "MR_NUM",
    "READING",
    "READ",
    "RDG",
    "PREAD",
    "PRESREAD",
    "PREV_RDG",
    "PRES_RDG",
    "CURR_RDG",
    "CONSUMPTION",
    "CONSUMED",
    "UNITS_CONSUMED",
    "BILLAMT",
    "BILL_AMT",
    "BILLNO",
    "BILL_NO",
    "BILL_CYCLE",
    "BILL_CYC",
    "BILLPERIOD",
    "KWH",
    "KVARH",
    "MDI",
    "BILL",
    "BILLING",
    "BILLCYCLE",
    "BILLMONTH",
    "BILLPERIOD",
    "TARIFF",
    "SANCTIONEDLOAD",
    "UNITS",
    "UNIT",
    "ENERGY",
    "CHARGE",
    "ARREARS",
    "DUEDATE",
    "DUEAMOUNT",
    "PAYMENT",
    "PAID",
    "RECEIPT",
    "VOUCHER",
    "INVOICE",
    "AMOUNT",
    "TAX",
    "GST",
    "FPA",
    "FUEL",
    "ADJUSTMENT",
    "SURCHARGE",
    "REFERENCE",
    "CUSTOMER",
    "CONSUMER",
    "CONNECTION",
    "FEEDER",
    "TRANSFORMER",
    "SUBDIV",
    "DIVISION",
    "CIRCLE",
    "REGION",
    "INSTALL",
    "MULTIPLIER",
    "METERSTATUS",
    "METERMAKE",
    "METERRENT",
    "PREVREAD",
    "PREVIOUSREAD",
    "CURRREAD",
    "CURRENTREAD",
    "PRESENTREAD",
    "LASTREAD",
    "READDATE",
    "READINGDATE",
    "BILLDATE",
)

MAX_COLUMNS_PER_TABLE = 30


def _normalize(value: str) -> str:
    return "".join(character for character in value.upper() if character.isalnum())


def _matching_terms(column_name: str) -> tuple[str, ...]:
    normalized = _normalize(column_name)
    return tuple(
        term for term in DOMAIN_TERMS if _normalize(term) in normalized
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
            matching_columns = []
            for column in columns:
                column_name = column["name"]
                terms = _matching_terms(column_name)
                if terms:
                    matching_columns.append(
                        (column_name, str(column["type"]), terms)
                    )
            if matching_columns:
                matches.append((table_name, matching_columns))
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Billing / meter metadata discovery failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS billing / meter metadata discovery")
    print("Oracle dictionary metadata only; no business rows were queried.")
    print(f"Oracle tables inspected: {len(table_names)}")
    print(f"Tables with billing/meter-related columns: {len(matches)}")
    print(f"Matched columns: {sum(len(columns) for _, columns in matches)}")

    for table_name, columns in matches:
        print(f"\nTABLE: {table_name} | matching columns={len(columns)}")
        for column_name, data_type, terms in columns[:MAX_COLUMNS_PER_TABLE]:
            print(
                f"  {column_name} | type={data_type} | "
                f"terms={','.join(terms)}"
            )
        remaining = len(columns) - MAX_COLUMNS_PER_TABLE
        if remaining > 0:
            print(f"  ... {remaining} additional matching columns")

    print(
        "\nThese are metadata discovery leads only. Similar names do not "
        "confirm report usage, data quality, relationships, or join direction."
    )
    print("No search routes, field permissions, joins, or LLM exposure were enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
