"""Inspect AMS billing table statistics and indexes without reading business rows.

This identifies candidate stable keys and join metadata before enabling search
routes. Oracle optimizer statistics may be stale and are not row-count proof.
"""
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

TABLES = (
    "AUDIT_OBSERVATIONS_BILL_DETAILS",
    "CUSTOMER_DATA",
    "TBL_BILLADJUSTMENTS",
    "TBL_BILLDETAILS",
    "TBL_MD_TARIFFS",
    "TBL_METERREADING",
    "TBL_PAYMENTDETAILS",
)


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

    try:
        with engine.connect() as connection:
            table_stats = _rows(
                connection,
                """
                SELECT TABLE_NAME, NUM_ROWS, BLOCKS, LAST_ANALYZED,
                       PARTITIONED, TEMPORARY
                FROM ALL_TABLES
                WHERE OWNER = 'AMS'
                  AND TABLE_NAME IN (
                    'AUDIT_OBSERVATIONS_BILL_DETAILS', 'CUSTOMER_DATA',
                    'TBL_BILLADJUSTMENTS', 'TBL_BILLDETAILS',
                    'TBL_MD_TARIFFS', 'TBL_METERREADING',
                    'TBL_PAYMENTDETAILS'
                  )
                ORDER BY TABLE_NAME
                """,
            )
            indexes = _rows(
                connection,
                """
                SELECT i.TABLE_NAME, i.INDEX_NAME, i.UNIQUENESS,
                       i.STATUS, i.NUM_ROWS, i.DISTINCT_KEYS,
                       ic.COLUMN_POSITION, ic.COLUMN_NAME
                FROM ALL_INDEXES i
                JOIN ALL_IND_COLUMNS ic
                  ON ic.INDEX_OWNER = i.OWNER
                 AND ic.INDEX_NAME = i.INDEX_NAME
                 AND ic.TABLE_NAME = i.TABLE_NAME
                WHERE i.TABLE_OWNER = 'AMS'
                  AND i.TABLE_NAME IN (
                    'AUDIT_OBSERVATIONS_BILL_DETAILS', 'CUSTOMER_DATA',
                    'TBL_BILLADJUSTMENTS', 'TBL_BILLDETAILS',
                    'TBL_MD_TARIFFS', 'TBL_METERREADING',
                    'TBL_PAYMENTDETAILS'
                  )
                ORDER BY i.TABLE_NAME, i.INDEX_NAME, ic.COLUMN_POSITION
                """,
            )
            constraints = _rows(
                connection,
                """
                SELECT c.TABLE_NAME, c.CONSTRAINT_NAME, c.CONSTRAINT_TYPE,
                       cc.COLUMN_NAME, cc.POSITION,
                       r.OWNER AS REFERENCED_OWNER,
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
                WHERE c.OWNER = 'AMS'
                  AND c.TABLE_NAME IN (
                    'AUDIT_OBSERVATIONS_BILL_DETAILS', 'CUSTOMER_DATA',
                    'TBL_BILLADJUSTMENTS', 'TBL_BILLDETAILS',
                    'TBL_MD_TARIFFS', 'TBL_METERREADING',
                    'TBL_PAYMENTDETAILS'
                  )
                  AND c.CONSTRAINT_TYPE IN ('P', 'U', 'R')
                ORDER BY c.TABLE_NAME, c.CONSTRAINT_NAME, cc.POSITION
                """,
            )
    except SQLAlchemyError as error:
        print(f"FAILED: {type(error).__name__}: {error}")
        return 1

    print("AMS BILLING TABLE STATISTICS")
    print("Dictionary metadata only; no business rows selected.")
    for row in table_stats:
        print(
            f"  {row['TABLE_NAME']} | estimated_rows={row['NUM_ROWS']} "
            f"| blocks={row['BLOCKS']} | last_analyzed={row['LAST_ANALYZED']} "
            f"| partitioned={row['PARTITIONED']} "
            f"| temporary={row['TEMPORARY']}"
        )

    print("\nINDEXES (UNIQUE INDEXES ARE KEY CANDIDATES, NOT PROOF)")
    if not indexes:
        print("  No visible indexes.")
    for row in indexes:
        print(
            f"  {row['TABLE_NAME']}.{row['INDEX_NAME']} "
            f"| {row['UNIQUENESS']} | {row['STATUS']} "
            f"| column[{row['COLUMN_POSITION']}]={row['COLUMN_NAME']} "
            f"| distinct_keys={row['DISTINCT_KEYS']}"
        )

    print("\nDECLARED PRIMARY / UNIQUE / FOREIGN KEYS")
    if not constraints:
        print("  No declared constraints.")
    for row in constraints:
        target = ""
        if row["REFERENCED_TABLE"]:
            target = (
                f" -> {row['REFERENCED_OWNER']}."
                f"{row['REFERENCED_TABLE']}.{row['REFERENCED_COLUMN']}"
            )
        print(
            f"  {row['TABLE_NAME']}.{row['COLUMN_NAME']} "
            f"| type={row['CONSTRAINT_TYPE']} "
            f"| {row['CONSTRAINT_NAME']}{target}"
        )

    print("\nNo routes or joins were enabled by this inspection.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
