"""Validate the small AMS tariff reference table before enabling search.

TBL_MD_TARIFFS is estimated at 62 rows. This script reads at most 100
reference rows, checks TRF_CODE null/duplicate counts, and prints only
allowlisted tariff-description fields. It does not touch large billing tables.
"""
from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

TABLE_NAME = "TBL_MD_TARIFFS"
DISPLAY_CANDIDATES = (
    "TRF_CODE",
    "TRF_ID",
    "TRF_ABBREVIATION",
    "TRF_DESCRIPTION",
    "GENERALMETER_CATEGORY",
    "INDUSTRIALMETER_CATEGORY",
)


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in .env.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    enable_read_only_transactions(engine)
    try:
        with engine.connect() as connection, connection.begin():
            metadata = MetaData()
            table = Table(
                TABLE_NAME,
                metadata,
                schema="AMS",
                autoload_with=connection,
            )
            available = set(table.c.keys())
            if "TRF_CODE" not in available:
                print("FAILED: AMS.TBL_MD_TARIFFS.TRF_CODE is missing.")
                return 1

            code = table.c.TRF_CODE
            summary = connection.execute(
                select(
                    func.count().label("ROW_COUNT"),
                    func.count(code).label("NON_NULL_CODES"),
                    func.count(func.distinct(code)).label("DISTINCT_CODES"),
                )
            ).mappings().one()

            duplicate_codes = connection.execute(
                select(code, func.count().label("OCCURRENCES"))
                .group_by(code)
                .having(func.count() > 1)
                .limit(10)
            ).mappings().all()

            selected_names = [
                name for name in DISPLAY_CANDIDATES if name in available
            ]
            statement = (
                select(*(table.c[name] for name in selected_names))
                .order_by(code.asc())
                .limit(100)
            )
            rows = connection.execute(statement).mappings().all()
    except SQLAlchemyError as error:
        print(f"FAILED: {type(error).__name__}: {error}")
        return 1
    finally:
        engine.dispose()

    row_count = int(summary["ROW_COUNT"])
    non_null = int(summary["NON_NULL_CODES"])
    distinct = int(summary["DISTINCT_CODES"])
    is_unique = row_count == non_null == distinct

    print("AMS TARIFF REFERENCE VALIDATION")
    print(f"Table: AMS.{TABLE_NAME}")
    print(f"Rows: {row_count}")
    print(f"Non-null TRF_CODE values: {non_null}")
    print(f"Distinct TRF_CODE values: {distinct}")
    print(f"TRF_CODE unique and non-null: {'YES' if is_unique else 'NO'}")
    print("Duplicate TRF_CODE values:")
    if duplicate_codes:
        for item in duplicate_codes:
            print(
                f"  {item['TRF_CODE']} | occurrences={item['OCCURRENCES']}"
            )
    else:
        print("  None")

    print("Available reviewed display columns:")
    print("  " + ", ".join(selected_names))
    print("Tariff reference rows (maximum 100):")
    for row in rows:
        values = " | ".join(
            f"{name}={row[name]}" for name in selected_names
        )
        print(f"  {values}")

    if not is_unique:
        print(
            "NOT READY: TRF_CODE cannot be used as the entity key. "
            "No Smart Search route has been enabled."
        )
        return 1

    print(
        "PASS: TRF_CODE is unique and non-null. "
        "This validates a candidate key only; registry integration is the next step."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
