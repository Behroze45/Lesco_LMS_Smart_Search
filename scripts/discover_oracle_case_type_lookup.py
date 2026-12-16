"""Discover CaseType/category lookup candidates from Oracle dictionary metadata.

No business rows are selected. The script does not infer a mapping or enable
any Smart Search field, filter, or relationship.
"""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle before running this inspector.")
        return 2

    schema = settings.oracle_schema
    if not schema or not schema.replace("_", "").isalnum():
        print("ERROR: ORACLE_SCHEMA must be configured to a safe schema name.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    statement = text(
        """
        SELECT
            TABLE_NAME AS "table_name",
            COLUMN_NAME AS "column_name",
            DATA_TYPE AS "data_type"
        FROM ALL_TAB_COLUMNS
        WHERE OWNER = :owner
          AND (
              UPPER(TABLE_NAME) LIKE '%TYPE%'
              OR UPPER(TABLE_NAME) LIKE '%CATEGORY%'
              OR UPPER(COLUMN_NAME) LIKE '%CASETYPE%'
              OR UPPER(COLUMN_NAME) LIKE '%CATEGORY%'
          )
        ORDER BY TABLE_NAME, COLUMN_ID
        """
    )

    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection:
            rows = connection.execute(
                statement, {"owner": schema.upper()}
            ).mappings().all()
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: CaseType metadata discovery failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS CaseType/category metadata discovery")
    print(f"Schema: {schema}")
    print("Oracle ALL_TAB_COLUMNS metadata only; no business rows queried.")
    print("Read-only transaction enabled; no Oracle objects modified.")
    print(f"Matching columns: {len(rows)}")
    if len(rows) > 300:
        print("Output capped at 300 columns; refine discovery before inspection.")
    for row in rows[:300]:
        print(
            f'{row["table_name"]}.{row["column_name"]}: '
            f'{row["data_type"]}'
        )
    print("Discovery complete. No lookup mapping or join was enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
