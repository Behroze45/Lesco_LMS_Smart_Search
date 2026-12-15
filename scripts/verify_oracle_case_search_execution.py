"""Run bounded, read-only Oracle Case search execution smoke tests.

The script executes the same Oracle adapter path used by application searches:
Case -> Advocate (LEFT OUTER, many-to-one) and Case -> Proceedings
(parent-key pagination, one-to-many). It reports table/row counts and column
labels only; it never prints case numbers, names, comments, or other row values.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.data_access.oracle_adapter import (
    OracleFieldReference,
    OracleQuery,
    OracleReadOnlyDataAccess,
)
from app.database.connection import engine


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in .env.")
        return 2
    if not settings.oracle_schema:
        print("ERROR: ORACLE_SCHEMA must identify the read-only LMS schema.")
        return 2

    try:
        adapter = OracleReadOnlyDataAccess(
            engine, schema=settings.oracle_schema
        )
        advocate_results = adapter.execute_search(
            OracleQuery(
                entity="case",
                columns=(
                    OracleFieldReference("case", "case_number"),
                    OracleFieldReference("advocate", "name"),
                ),
                limit=3,
                title="Case and Advocate smoke test",
            )
        )
        if len(advocate_results) != 1:
            raise RuntimeError("Case-Advocate search did not return one result table.")
        advocate_table = advocate_results[0]["table"]
        if len(advocate_table.rows) > 3:
            raise RuntimeError("Case-Advocate search exceeded its parent row limit.")

        proceeding_results = adapter.execute_search(
            OracleQuery(
                entity="case",
                columns=(
                    OracleFieldReference("case", "case_number"),
                    OracleFieldReference("case_proceeding", "hearing_date"),
                ),
                limit=3,
                title="Case and Proceedings smoke test",
            )
        )
        if len(proceeding_results) != 2:
            raise RuntimeError(
                "Case-Proceedings search did not return separate parent and child tables."
            )
        parent_table = proceeding_results[0]["table"]
        child_table = proceeding_results[1]["table"]
        if len(parent_table.rows) > 3:
            raise RuntimeError("Case-Proceedings parent page exceeded three records.")
        if len(child_table.rows) > 5_000:
            raise RuntimeError("Case-Proceedings child result exceeded its safety limit.")

    except (SQLAlchemyError, ValueError, TypeError, KeyError, RuntimeError) as error:
        print(
            "FAILED: Read-only Oracle Case search execution. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Oracle Case search execution smoke test")
    print("Read-only SELECTs only; business row values are not displayed.")
    print(
        "Case + Advocate: "
        f"{len(advocate_table.rows)} rows; columns={advocate_table.columns}"
    )
    print(
        "Case + Proceedings parent table: "
        f"{len(parent_table.rows)} rows; columns={parent_table.columns}"
    )
    print(
        "Case + Proceedings related table: "
        f"{len(child_table.rows)} rows; columns={child_table.columns}"
    )
    print("PASS: both approved joined-search execution paths completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
