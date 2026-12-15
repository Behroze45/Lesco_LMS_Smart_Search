"""Inspect AMS billing table statistics, indexes and constraints.

Metadata only: no business rows are selected. Optimizer row counts can be stale.
"""
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

TABLE_LIST = (
    "'AUDIT_OBSERVATIONS_BILL_DETAILS', 'CUSTOMER_DATA', "
    "'TBL_BILLADJUSTMENTS', 'TBL_BILLDETAILS', 'TBL_MD_TARIFFS', "
    "'TBL_METERREADING', 'TBL_PAYMENTDETAILS'"
)
TABLES = (
    "AUDIT_OBSERVATIONS_BILL_DETAILS",
    "CUSTOMER_DATA",
    "TBL_BILLADJUSTMENTS",
    "TBL_BILLDETAILS",
    "TBL_MD_TARIFFS",
    "TBL_METERREADING",
    "TBL_PAYMENTDETAILS",
)


def _rows(connection, statement: str):
    result = connection.execute(text(statement)).mappings().all()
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
                f"""
                SELECT TABLE_NAME, NUM_ROWS, BLOCKS, LAST_ANALYZED,
                       PARTITIONED, TEMPORARY
                FROM ALL_TABLES
                WHERE OWNER = 'AMS' AND TABLE_NAME IN ({TABLE_LIST})
                ORDER BY TABLE_NAME
                """,
            )
            indexes = _rows(
                connection,
                f"""
                SELECT OWNER AS INDEX_OWNER, TABLE_OWNER, TABLE_NAME,
                       INDEX_NAME, UNIQUENESS, STATUS, VISIBILITY,
                       PARTITIONED, NUM_ROWS, DISTINCT_KEYS
                FROM ALL_INDEXES
                WHERE TABLE_OWNER = 'AMS' AND TABLE_NAME IN ({TABLE_LIST})
                ORDER BY TABLE_NAME, INDEX_NAME
                """,
            )
            index_columns = _rows(
                connection,
                f"""
                SELECT INDEX_OWNER, TABLE_OWNER, TABLE_NAME, INDEX_NAME,
                       COLUMN_POSITION, COLUMN_NAME, DESCEND
                FROM ALL_IND_COLUMNS
                WHERE TABLE_OWNER = 'AMS' AND TABLE_NAME IN ({TABLE_LIST})
                ORDER BY TABLE_NAME, INDEX_NAME, COLUMN_POSITION
                """,
            )
            constraints = _rows(
                connection,
                f"""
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
                  AND c.TABLE_NAME IN ({TABLE_LIST})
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

    print("\\nINDEXES")
    for row in indexes:
        print(
            f"  {row['TABLE_NAME']}.{row['INDEX_NAME']} "
            f"| owner={row['INDEX_OWNER']} | {row['UNIQUENESS']} "
            f"| status={row['STATUS']} | visible={row['VISIBILITY']} "
            f"| distinct_keys={row['DISTINCT_KEYS']}"
        )
    if not indexes:
        print("  No visible index metadata returned.")

    print("\\nINDEX COLUMNS")
    for row in index_columns:
        print(
            f"  {row['TABLE_NAME']}.{row['INDEX_NAME']} "
            f"| {row['COLUMN_POSITION']}:{row['COLUMN_NAME']} "
            f"| descending={row['DESCEND']}"
        )
    if not index_columns:
        print("  No index-column metadata returned.")

    print("\\nDECLARED PRIMARY / UNIQUE / FOREIGN KEYS")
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
    if not constraints:
        print("  No declared constraints.")

    print("\\nNo routes or joins were enabled by this inspection.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
