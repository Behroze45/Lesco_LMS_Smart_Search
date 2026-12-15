"""Verify the configured Oracle per-round-trip timeout on a live pooled connection.

This performs only SELECT 1 FROM DUAL and displays no LMS business data.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in your local .env.")
        return 2

    from app.database.connection import engine

    try:
        with engine.connect() as connection:
            raw_connection = connection.connection.driver_connection
            actual_timeout = getattr(raw_connection, "call_timeout", None)
            expected_timeout = settings.oracle_call_timeout_ms
            if actual_timeout != expected_timeout:
                print(
                    "FAILED: Oracle connection call_timeout does not match "
                    f"configuration (expected={expected_timeout}, "
                    f"actual={actual_timeout})."
                )
                return 1

            result = connection.exec_driver_sql("SELECT 1 FROM DUAL").scalar_one()
            if result != 1:
                print("FAILED: Oracle read-only connectivity check returned unexpected data.")
                return 1

        print("PASS: Oracle pooled connection has the configured call_timeout.")
        print(f"Configured per-round-trip timeout: {expected_timeout} ms")
        print("PASS: SELECT 1 FROM DUAL succeeded.")
        print("No LMS business rows were selected; no writes were attempted.")
        return 0
    except (SQLAlchemyError, AttributeError, TypeError, ValueError) as error:
        print(
            "FAILED: Oracle timeout smoke test failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
