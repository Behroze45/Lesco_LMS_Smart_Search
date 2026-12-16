"""Validate the small AMS tariff reference table before enabling search.

Uses Oracle dictionary SQL and explicitly quoted owner/table identifiers because
SQLAlchemy reflection may not resolve cross-schema AMS objects for this account.
Only the small tariff reference table is read; large billing tables are untouched.
"""
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

OWNER = "AMS"
TABLE_NAME = "TBL_MD_TARIFFS"
DISPLAY_CANDIDATES = (
    "TRF_CODE",
    "TRF_ID",
    "TRF_ABBREVIATION",
    "TRF_DESCRIPTION",
    "GENERALMETER_CATEGORY",
    "INDUSTRIALMETER_CATEGORY",
)
EXPECTED_TYPES = {
    "TRF_CODE": "numeric",
    "TRF_ID": "numeric",
    "TRF_ABBREVIATION": "text",
    "TRF_DESCRIPTION": "text",
    "GENERALMETER_CATEGORY": "text",
    "INDUSTRIALMETER_CATEGORY": "text",
}


def _logical_type(data_type: str) -> str | None:
    normalized = data_type.upper().strip()
    if normalized.startswith(("NUMBER", "FLOAT", "INTEGER", "DECIMAL")):
        return "numeric"
    if normalized.startswith(
        ("VARCHAR", "NVARCHAR", "CHAR", "NCHAR", "CLOB", "NCLOB", "LONG")
    ):
        return "text"
    if normalized.startswith(("DATE", "TIMESTAMP")):
        return "date"
    return None


def _rows(connection, statement: str, parameters: dict | None = None):
    result = connection.execute(text(statement), parameters or {}).mappings().all()
    return [
        {str(key).upper(): value for key, value in row.items()}
        for row in result
    ]


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in .env.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    enable_read_only_transactions(engine)
    try:
        with engine.connect() as connection, connection.begin():
            columns = _rows(
                connection,
                """
                SELECT COLUMN_NAME, DATA_TYPE
                FROM ALL_TAB_COLUMNS
                WHERE OWNER = :owner AND TABLE_NAME = :table_name
                ORDER BY COLUMN_ID
                """,
                {"owner": OWNER, "table_name": TABLE_NAME},
            )
            available = {row["COLUMN_NAME"] for row in columns}
            column_types = {
                row["COLUMN_NAME"]: _logical_type(row["DATA_TYPE"])
                for row in columns
            }
            if not available:
                print(
                    "FAILED: Oracle dictionary did not expose "
                    "AMS.TBL_MD_TARIFFS columns."
                )
                return 1
            if "TRF_CODE" not in available:
                print("FAILED: AMS.TBL_MD_TARIFFS.TRF_CODE is missing.")
                return 1

            summary_rows = _rows(
                connection,
                """
                SELECT COUNT(*) AS ROW_COUNT,
                       COUNT(TRF_CODE) AS NON_NULL_CODES,
                       COUNT(DISTINCT TRF_CODE) AS DISTINCT_CODES
                FROM "AMS"."TBL_MD_TARIFFS"
                """,
            )
            summary = summary_rows[0]
            duplicate_codes = _rows(
                connection,
                """
                SELECT TRF_CODE, COUNT(*) AS OCCURRENCES
                FROM "AMS"."TBL_MD_TARIFFS"
                GROUP BY TRF_CODE
                HAVING COUNT(*) > 1
                FETCH FIRST 10 ROWS ONLY
                """,
            )
            selected_names = [
                name for name in DISPLAY_CANDIDATES if name in available
            ]
            select_list = ", ".join(f'"{name}"' for name in selected_names)
            rows = _rows(
                connection,
                f"""
                SELECT {select_list}
                FROM "AMS"."TBL_MD_TARIFFS"
                ORDER BY "TRF_CODE"
                FETCH FIRST 100 ROWS ONLY
                """,
            )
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
    print(f"Table: {OWNER}.{TABLE_NAME}")
    print(f"Rows: {row_count}")
    print(f"Non-null TRF_CODE values: {non_null}")
    print(f"Distinct TRF_CODE values: {distinct}")
    print(f"TRF_CODE unique and non-null: {'YES' if is_unique else 'NO'}")
    print("Duplicate TRF_CODE values:")
    if duplicate_codes:
        for item in duplicate_codes:
            print(f"  {item['TRF_CODE']} | occurrences={item['OCCURRENCES']}")
    else:
        print("  None")

    print("Reviewed column type checks:")
    type_checks = []
    for name, expected in EXPECTED_TYPES.items():
        actual = column_types.get(name)
        passed = actual == expected
        type_checks.append(passed)
        status = "PASS" if passed else "FAIL"
        print(
            f"  {name}: expected={expected}, "
            f"actual={actual or 'unsupported/missing'}, {status}"
        )
    print("Available reviewed display columns:")
    print("  " + ", ".join(selected_names))
    print("Tariff reference rows (maximum 100):")
    for row in rows:
        print("  " + " | ".join(f"{name}={row[name]}" for name in selected_names))

    if not is_unique or not all(type_checks):
        print(
            "NOT READY: tariff key or mapped column types do not match the "
            "reviewed registry. Correct the mapping before deployment."
        )
        return 1

    print(
        "PASS: TRF_CODE is unique and non-null; all six mapped physical "
        "column types match the registry."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
