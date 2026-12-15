"""Inspect AMS dictionary metadata for billing-table access paths.

No business rows are selected. No SQL plans are executed and no routes/joins
are enabled. The output identifies index visibility and candidate column
statistics so a later bounded validation can be designed safely.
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
CANDIDATE_COLUMNS = (
    "CUST_ID",
    "MCUST_ID",
    "CUST_B_ID_REF",
    "CUSTOMER_ID",
    "REFERENCE_NO",
    "BILLCYC_ID",
    "DOC_BILLCYC_ID_REF",
    "UMRD_CUST_ID_REF",
    "TRF_CODE",
    "UMRMD_METERNUBER",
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

    table_names = ", ".join(f"'{name}'" for name in TABLES)
    column_names = ", ".join(f"'{name}'" for name in CANDIDATE_COLUMNS)

    try:
        with engine.connect() as connection:
            columns = _rows(
                connection,
                f"""
                SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, DATA_LENGTH,
                       DATA_PRECISION, DATA_SCALE, NULLABLE
                FROM ALL_TAB_COLUMNS
                WHERE OWNER = 'AMS'
                  AND TABLE_NAME IN ({table_names})
                  AND (
                    COLUMN_NAME IN ({column_names})
                    OR COLUMN_NAME LIKE '%CUST%'
                    OR COLUMN_NAME LIKE '%BILL%'
                    OR COLUMN_NAME LIKE '%CYCLE%'
                    OR COLUMN_NAME LIKE '%METER%'
                    OR COLUMN_NAME LIKE '%REF%'
                  )
                ORDER BY TABLE_NAME, COLUMN_ID
                """,
            )
            index_metadata = _rows(
                connection,
                f"""
                SELECT TABLE_NAME, INDEX_NAME, INDEX_TYPE, UNIQUENESS,
                       STATUS, VISIBILITY, PARTITIONED, TABLESPACE_NAME
                FROM ALL_INDEXES
                WHERE TABLE_OWNER = 'AMS'
                  AND TABLE_NAME IN ({table_names})
                ORDER BY TABLE_NAME, INDEX_NAME
                """,
            )
            column_stats = _rows(
                connection,
                f"""
                SELECT TABLE_NAME, COLUMN_NAME, NUM_DISTINCT, NUM_NULLS,
                       DENSITY, HISTOGRAM, LAST_ANALYZED
                FROM ALL_TAB_COL_STATISTICS
                WHERE OWNER = 'AMS'
                  AND TABLE_NAME IN ({table_names})
                  AND (
                    COLUMN_NAME IN ({column_names})
                    OR COLUMN_NAME LIKE '%CUST%'
                    OR COLUMN_NAME LIKE '%BILL%'
                    OR COLUMN_NAME LIKE '%CYCLE%'
                    OR COLUMN_NAME LIKE '%METER%'
                    OR COLUMN_NAME LIKE '%REF%'
                  )
                ORDER BY TABLE_NAME, COLUMN_NAME
                """,
            )
            partitions = _rows(
                connection,
                f"""
                SELECT TABLE_NAME, COUNT(*) AS PARTITION_COUNT
                FROM ALL_TAB_PARTITIONS
                WHERE TABLE_OWNER = 'AMS'
                  AND TABLE_NAME IN ({table_names})
                GROUP BY TABLE_NAME
                ORDER BY TABLE_NAME
                """,
            )
    except SQLAlchemyError as error:
        print(f"FAILED: {type(error).__name__}: {error}")
        return 1

    print("AMS CANDIDATE COLUMN DEFINITIONS")
    print("Dictionary metadata only; no business rows selected.")
    for row in columns:
        print(
            f"  {row['TABLE_NAME']}.{row['COLUMN_NAME']} "
            f"| {row['DATA_TYPE']}({row['DATA_LENGTH']}) "
            f"| precision={row['DATA_PRECISION']} "
            f"| scale={row['DATA_SCALE']} | nullable={row['NULLABLE']}"
        )

    print("\\nAMS INDEX METADATA")
    if not index_metadata:
        print("  No indexes visible to the LMS account for these tables.")
    for row in index_metadata:
        print(
            f"  {row['TABLE_NAME']}.{row['INDEX_NAME']} "
            f"| type={row['INDEX_TYPE']} | {row['UNIQUENESS']} "
            f"| status={row['STATUS']} | visibility={row['VISIBILITY']} "
            f"| partitioned={row['PARTITIONED']} "
            f"| tablespace={row['TABLESPACE_NAME']}"
        )

    print("\\nCANDIDATE COLUMN STATISTICS (ESTIMATES)")
    for row in column_stats:
        print(
            f"  {row['TABLE_NAME']}.{row['COLUMN_NAME']} "
            f"| distinct={row['NUM_DISTINCT']} | nulls={row['NUM_NULLS']} "
            f"| density={row['DENSITY']} | histogram={row['HISTOGRAM']} "
            f"| analyzed={row['LAST_ANALYZED']}"
        )

    print("\\nPARTITION METADATA")
    if not partitions:
        print("  No table partitions reported.")
    for row in partitions:
        print(f"  {row['TABLE_NAME']} | partitions={row['PARTITION_COUNT']}")

    print("\\nNo business rows, execution plans, routes or joins were accessed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
