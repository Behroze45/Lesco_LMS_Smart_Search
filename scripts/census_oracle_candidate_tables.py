"""Count discovered LMS candidate tables using read-only aggregate queries.

Only table names and row counts are printed. No business values are selected,
displayed, or persisted; this census does not enable Smart Search mappings.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CANDIDATE_TABLES = (
    "AdvocatePayments",
    "CounselEngagements",
    "DirectionCaseActions",
    "PartyOfficeInstructions",
    "TBL_CourtClerk",
    "TBL_CourtClerkDesignation",
    "CaseAttachments",
    "CaseApproval",
    "OfficeAddress",
    "MultiOfcCases",
    "Documents",
    "Courts",
    "Offices",
)


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this census."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    counts: dict[str, int] = {}
    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=settings.oracle_schema))
        missing = [name for name in CANDIDATE_TABLES if name not in available]
        found = [name for name in CANDIDATE_TABLES if name in available]

        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            for name in found:
                table = Table(
                    name,
                    metadata,
                    schema=settings.oracle_schema,
                    autoload_with=connection,
                )
                statement = select(func.count()).select_from(table)
                counts[name] = int(connection.execute(statement).scalar_one())

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Oracle read-only table census failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS candidate-table read-only data census")
    print("Aggregate row counts only; no business values or personal data displayed.")
    print(f"Candidate tables: {len(CANDIDATE_TABLES)}")
    print(f"Tables found: {len(counts)}")
    print(f"Tables missing: {len(missing)}")
    print("\nROW COUNTS")
    for name in CANDIDATE_TABLES:
        if name in counts:
            print(f"{name}: {counts[name]:,}")
        else:
            print(f"{name}: MISSING")

    print("\nRead-only transaction guard was enabled; no writes were attempted.")
    print(
        "Counts prioritize validation only; they do not enable any table, "
        "field, search route, or join."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
