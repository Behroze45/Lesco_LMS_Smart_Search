"""Validate DirectionCaseActions references using Oracle aggregate queries only.

No action remarks, office details, personal values, or business rows are
displayed or persisted. This validation does not enable mappings or joins.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

ACTION_TABLE = "DirectionCaseActions"
DIRECTION_CASE_TABLE = "DirectionCases"
OFFICE_TABLE = "Offices"
REQUIRED_COLUMNS = (
    "ActionId",
    "DirectionCaseId",
    "ActionType",
    "ComplianceStatus",
    "ActionDate",
    "Remarks",
    "OfficeId",
    "AddedBy",
    "AddedDatetime",
)


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _count_where(table: Table, condition):
    return select(func.count()).select_from(table).where(condition)


def _duplicate_metrics(connection, table: Table, column_name: str) -> tuple[int, int]:
    duplicate_groups = (
        select(
            table.c[column_name].label("duplicate_key"),
            (func.count() - 1).label("duplicate_excess"),
        )
        .where(table.c[column_name].is_not(None))
        .group_by(table.c[column_name])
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
        required_tables = {ACTION_TABLE, DIRECTION_CASE_TABLE, OFFICE_TABLE}
        missing_tables = sorted(required_tables - available)
        if missing_tables:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing_tables:
                print(f"  - {name}")
            return 1

        action_columns = {
            column["name"]
            for column in inspector.get_columns(
                ACTION_TABLE, schema=settings.oracle_schema
            )
        }
        missing_columns = sorted(set(REQUIRED_COLUMNS) - action_columns)
        if missing_columns:
            print("FAILED: DirectionCaseActions required column(s) are missing:")
            for name in missing_columns:
                print(f"  - {name}")
            return 1

        primary_key = tuple(
            inspector.get_pk_constraint(
                ACTION_TABLE, schema=settings.oracle_schema
            ).get("constrained_columns")
            or ()
        )
        if primary_key != ("ActionId",):
            print(
                "REVIEW REQUIRED: DirectionCaseActions declared primary key "
                f"is {primary_key or '(none)'}, expected ('ActionId',)."
            )
            return 1

        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            actions = Table(
                ACTION_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )
            direction_cases = Table(
                DIRECTION_CASE_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )
            offices = Table(
                OFFICE_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )

            row_count = _count(
                connection, select(func.count()).select_from(actions)
            )
            null_ids = _count(
                connection, _count_where(actions, actions.c.ActionId.is_(None))
            )
            duplicate_groups, duplicate_excess = _duplicate_metrics(
                connection, actions, "ActionId"
            )

            direction_case_non_null = _count(
                connection,
                _count_where(actions, actions.c.DirectionCaseId.is_not(None)),
            )
            direction_case_matched = _count(
                connection,
                select(func.count(func.distinct(actions.c.ActionId)))
                .select_from(
                    actions.join(
                        direction_cases,
                        actions.c.DirectionCaseId
                        == direction_cases.c.DirectionCaseId,
                    )
                ),
            )

            office_non_null = _count(
                connection,
                _count_where(actions, actions.c.OfficeId.is_not(None)),
            )
            office_matched = _count(
                connection,
                select(func.count(func.distinct(actions.c.ActionId)))
                .select_from(
                    actions.join(offices, actions.c.OfficeId == offices.c.OfficeId)
                ),
            )
            office_duplicate_groups, office_duplicate_excess = _duplicate_metrics(
                connection, offices, "OfficeId"
            )

            null_action_type = _count(
                connection,
                _count_where(actions, actions.c.ActionType.is_(None)),
            )
            null_compliance_status = _count(
                connection,
                _count_where(actions, actions.c.ComplianceStatus.is_(None)),
            )

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: DirectionCaseActions read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS DirectionCaseActions read-only validation")
    print("Aggregate checks only; no action remarks or personal values displayed.")
    print(f"Action rows: {row_count}")
    print(f"ActionId NULL rows: {null_ids}")
    print(f"ActionId duplicate groups: {duplicate_groups}")
    print(f"ActionId duplicate excess rows: {duplicate_excess}")
    print(
        "DirectionCaseId: "
        f"non-null={direction_case_non_null}, matched={direction_case_matched}, "
        f"unmatched={direction_case_non_null - direction_case_matched}"
    )
    print(
        "OfficeId (candidate reference only): "
        f"non-null={office_non_null}, matched={office_matched}, "
        f"unmatched={office_non_null - office_matched}"
    )
    print(
        "Offices.OfficeId duplicate groups/excess: "
        f"{office_duplicate_groups}/{office_duplicate_excess}"
    )
    print(f"Rows with NULL ActionType: {null_action_type}")
    print(f"Rows with NULL ComplianceStatus: {null_compliance_status}")
    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "These results are validation evidence only; they do not enable "
        "DirectionCaseActions search or joins."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
