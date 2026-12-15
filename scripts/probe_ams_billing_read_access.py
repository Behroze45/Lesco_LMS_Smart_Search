"""Probe read-only SELECT access to the discovered AMS billing tables.

The script reads no business values. It checks whether the configured LMS
Oracle account can perform a bounded SELECT against each approved candidate.
"""
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CANDIDATE_TABLES = (
    "AUDIT_OBSERVATIONS_BILL_DETAILS",
    "CUSTOMER_DATA",
    "TBL_BILLADJUSTMENTS",
    "TBL_BILLDETAILS",
    "TBL_MD_TARIFFS",
    "TBL_METERREADING",
    "TBL_PAYMENTDETAILS",
)


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in .env.")
        return 2

    from app.database.connection import engine

    failures = 0
    print("AMS BILLING / METER READ-ACCESS PROBE")
    print("Read-only bounded SELECT 1 probes; no business values retrieved.")

    try:
        with engine.connect() as connection:
            for table_name in CANDIDATE_TABLES:
                statement = text(
                    f'SELECT 1 FROM "AMS"."{table_name}" WHERE ROWNUM = 1'
                )
                try:
                    connection.execute(statement).first()
                    print(f"  ACCESSIBLE: AMS.{table_name}")
                except SQLAlchemyError as error:
                    failures += 1
                    code = getattr(getattr(error, "orig", None), "args", ())
                    print(
                        f"  NOT ACCESSIBLE: AMS.{table_name} "
                        f"({type(error).__name__}; {str(code)[:180]})"
                    )
    except SQLAlchemyError as error:
        print(f"FAILED: {type(error).__name__}: {error}")
        return 1

    print(
        f"\nAccessible: {len(CANDIDATE_TABLES) - failures}/"
        f"{len(CANDIDATE_TABLES)}"
    )
    if failures:
        print("Some AMS tables need grants or a different approved data connection.")
        return 1
    print("All candidate tables passed the bounded read-access probe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
