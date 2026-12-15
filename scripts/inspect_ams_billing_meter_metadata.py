"""Inspect AMS billing and meter report candidates using Oracle metadata only.

No business rows are selected and no report routines are executed.
"""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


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

    owner = "AMS"
    focus_tables = (
        "TBL_BILLDETAILS",
        "TBL_METERREADING",
        "TBL_PAYMENTDETAILS",
        "TBL_BILLADJUSTMENTS",
    )
    try:
        with engine.connect() as connection:
            candidates = _rows(
                connection,
                """
                SELECT TABLE_NAME
                FROM ALL_TABLES
                WHERE OWNER = :owner
                  AND (
                    REGEXP_LIKE(
                      UPPER(TABLE_NAME),
                      'BILL|METER|CUSTOMER|CONSUMER|TARIFF|CYCLE|READ|PAYMENT'
                    )
                  )
                ORDER BY TABLE_NAME
                """,
                {"owner": owner},
            )
            candidate_names = sorted(
                {row["TABLE_NAME"] for row in candidates}
                | set(focus_tables)
            )
            table_parameters = {"owner": owner}
            table_placeholders = []
            for index, table_name in enumerate(candidate_names):
                key = f"table_{index}"
                table_placeholders.append(f":{key}")
                table_parameters[key] = table_name
            table_filter = ", ".join(table_placeholders)
            columns = _rows(
                connection,
                f"""
                SELECT TABLE_NAME, COLUMN_ID, COLUMN_NAME, DATA_TYPE,
                       DATA_LENGTH, DATA_PRECISION, DATA_SCALE, NULLABLE
                FROM ALL_TAB_COLUMNS
                WHERE OWNER = :owner
                  AND TABLE_NAME IN ({table_filter})
                ORDER BY TABLE_NAME, COLUMN_ID
                """,
                table_parameters,
            )
            constraints = _rows(
                connection,
                f"""
                SELECT c.TABLE_NAME, c.CONSTRAINT_NAME, c.CONSTRAINT_TYPE,
                       cc.COLUMN_NAME, cc.POSITION,
                       c.R_CONSTRAINT_NAME,
                       r.TABLE_NAME AS REFERENCED_TABLE,
                       rcc.COLUMN_NAME AS REFERENCED_COLUMN
                FROM ALL_CONSTRAINTS c
                LEFT JOIN ALL_CONS_COLUMNS cc
                  ON cc.OWNER = c.OWNER
                 AND cc.CONSTRAINT_NAME = c.CONSTRAINT_NAME
                 AND cc.TABLE_NAME = c.TABLE_NAME
                LEFT JOIN ALL_CONSTRAINTS r
                  ON r.OWNER = c.R_OWNER
                 AND r.CONSTRAINT_NAME = c.R_CONSTRAINT_NAME
                LEFT JOIN ALL_CONS_COLUMNS rcc
                  ON rcc.OWNER = r.OWNER
                 AND rcc.CONSTRAINT_NAME = r.CONSTRAINT_NAME
                 AND rcc.TABLE_NAME = r.TABLE_NAME
                 AND rcc.POSITION = cc.POSITION
                WHERE c.OWNER = :owner
                  AND c.TABLE_NAME IN ({table_filter})
                  AND c.CONSTRAINT_TYPE IN ('P', 'U', 'R')
                ORDER BY c.TABLE_NAME, c.CONSTRAINT_NAME, cc.POSITION
                """,
                table_parameters,
            )
    except SQLAlchemyError as error:
        print(f"FAILED: {type(error).__name__}: {error}")
        return 1

    print("AMS BILLING / METER METADATA INSPECTION")
    print("Metadata only; no business rows selected; no routines executed.")
    print(f"Candidate table names: {len(candidate_names)}")
    for name in candidate_names:
        print(f"  {name}")

    print("\nCANDIDATE TABLE COLUMNS")
    for row in columns:
        print(
            f"  {row['TABLE_NAME']}.{row['COLUMN_NAME']} "
            f"| {row['DATA_TYPE']}({row['DATA_LENGTH']}) "
            f"| precision={row['DATA_PRECISION']} "
            f"| scale={row['DATA_SCALE']} "
            f"| nullable={row['NULLABLE']}"
        )

    print("\nPRIMARY / UNIQUE / FOREIGN KEY CONSTRAINTS")
    if not constraints:
        print("  No declared PK, unique, or FK constraints on candidate tables.")
    for row in constraints:
        reference = ""
        if row["REFERENCED_TABLE"]:
            reference = (
                f" -> {row['REFERENCED_TABLE']}.{row['REFERENCED_COLUMN']}"
            )
        print(
            f"  {row['TABLE_NAME']}.{row['COLUMN_NAME']} "
            f"| type={row['CONSTRAINT_TYPE']} "
            f"| {row['CONSTRAINT_NAME']}{reference}"
        )
    print("\nNo joins or search routes have been enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
