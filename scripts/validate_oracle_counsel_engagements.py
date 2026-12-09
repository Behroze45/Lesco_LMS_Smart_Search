"""Validate CounselEngagements keys and references using aggregate queries only.

No engagement details, personal values, or business rows are displayed or
persisted. This validation does not enable search mappings or joins.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

ENGAGEMENT_TABLE = "CounselEngagements"
CASE_TABLE = "Cases"
ADVOCATE_TABLE = "AdvocateInformation"
REQUIRED_COLUMNS = (
    "EngagementId",
    "CaseId",
    "AdvocateId",
    "EngagedOn",
    "EngagedBy",
    "CancelledOn",
    "CancelledBy",
    "CancelReason",
    "AddedDatetime",
)


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _count_where(table: Table, condition):
    return select(func.count()).select_from(table).where(condition)


def _duplicate_key_metrics(connection, table: Table) -> tuple[int, int]:
    duplicate_groups = (
        select(
            table.c.EngagementId.label("duplicate_key"),
            (func.count() - 1).label("duplicate_excess"),
        )
        .where(table.c.EngagementId.is_not(None))
        .group_by(table.c.EngagementId)
        .having(func.count() > 1)
        .subquery()
    )
    groups = _count(
        connection, select(func.count()).select_from(duplicate_groups)
    )
    excess = _count(
        connection,
        select(func.coalesce(func.sum(duplicate_groups.c.duplicate_excess), 0)),
    )
    return groups, excess


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this validation."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=settings.oracle_schema))
        required_tables = {ENGAGEMENT_TABLE, CASE_TABLE, ADVOCATE_TABLE}
        missing_tables = sorted(required_tables - available)
        if missing_tables:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing_tables:
                print(f"  - {name}")
            return 1

        engagement_columns = {
            column["name"]
            for column in inspector.get_columns(
                ENGAGEMENT_TABLE, schema=settings.oracle_schema
            )
        }
        missing_columns = sorted(set(REQUIRED_COLUMNS) - engagement_columns)
        if missing_columns:
            print("FAILED: CounselEngagements required column(s) are missing:")
            for name in missing_columns:
                print(f"  - {name}")
            return 1

        primary_key = tuple(
            inspector.get_pk_constraint(
                ENGAGEMENT_TABLE, schema=settings.oracle_schema
            ).get("constrained_columns")
            or ()
        )
        if primary_key != ("EngagementId",):
            print(
                "REVIEW REQUIRED: CounselEngagements declared primary key "
                f"is {primary_key or '(none)'}, expected ('EngagementId',)."
            )
            return 1

        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            engagements = Table(
                ENGAGEMENT_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )
            cases = Table(
                CASE_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )
            advocates = Table(
                ADVOCATE_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )

            row_count = _count(
                connection, select(func.count()).select_from(engagements)
            )
            null_ids = _count(
                connection,
                _count_where(engagements, engagements.c.EngagementId.is_(None)),
            )
            duplicate_groups, duplicate_excess = _duplicate_key_metrics(
                connection, engagements
            )

            case_non_null = _count(
                connection,
                _count_where(engagements, engagements.c.CaseId.is_not(None)),
            )
            case_matched = _count(
                connection,
                select(func.count()).select_from(
                    engagements.join(
                        cases, engagements.c.CaseId == cases.c.CaseId
                    )
                ),
            )
            advocate_non_null = _count(
                connection,
                _count_where(engagements, engagements.c.AdvocateId.is_not(None)),
            )
            advocate_matched = _count(
                connection,
                select(func.count()).select_from(
                    engagements.join(
                        advocates,
                        engagements.c.AdvocateId == advocates.c.AdvocateId,
                    )
                ),
            )
            cancelled_rows = _count(
                connection,
                _count_where(engagements, engagements.c.CancelledOn.is_not(None)),
            )

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: CounselEngagements read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS CounselEngagements read-only validation")
    print("Aggregate checks only; no engagement or personal values displayed.")
    print(f"Engagement rows: {row_count}")
    print(f"EngagementId NULL rows: {null_ids}")
    print(f"EngagementId duplicate groups: {duplicate_groups}")
    print(f"EngagementId duplicate excess rows: {duplicate_excess}")
    print(
        "CaseId: "
        f"non-null={case_non_null}, matched={case_matched}, "
        f"unmatched={case_non_null - case_matched}"
    )
    print(
        "AdvocateId: "
        f"non-null={advocate_non_null}, matched={advocate_matched}, "
        f"unmatched={advocate_non_null - advocate_matched}"
    )
    print(f"Cancelled engagements (CancelledOn populated): {cancelled_rows}")
    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "These results are validation evidence only; they do not enable "
        "CounselEngagements search or joins."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
