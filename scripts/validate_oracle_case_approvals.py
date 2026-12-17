"""Validate CaseApproval keys and case references using aggregate queries only.

No approval remarks, user values, or business rows are selected or displayed.
This validation does not enable search mappings or joins.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

APPROVAL_TABLE = "CaseApproval"
CASE_TABLE = "Cases"
REQUIRED_COLUMNS = (
    "CaseApprovalId",
    "CaseId",
    "ApprovalStatus",
    "RequestedBy",
    "RequestedDatetime",
    "ReviewedBy",
    "ReviewedDatetime",
    "ReviewRemarks",
)


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _count_where(table: Table, condition):
    return select(func.count()).select_from(table).where(condition)


def _duplicate_key_metrics(connection, table: Table) -> tuple[int, int]:
    duplicate_groups = (
        select(
            table.c.CaseApprovalId.label("duplicate_key"),
            (func.count() - 1).label("duplicate_excess"),
        )
        .where(table.c.CaseApprovalId.is_not(None))
        .group_by(table.c.CaseApprovalId)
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
            "running this read-only validation."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        inspector = inspect(engine)
        available = set(
            inspector.get_table_names(schema=settings.oracle_schema)
        )
        missing_tables = sorted({APPROVAL_TABLE, CASE_TABLE} - available)
        if missing_tables:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing_tables:
                print(f"  - {name}")
            return 1

        columns = {
            column["name"]
            for column in inspector.get_columns(
                APPROVAL_TABLE, schema=settings.oracle_schema
            )
        }
        missing_columns = sorted(set(REQUIRED_COLUMNS) - columns)
        if missing_columns:
            print("FAILED: CaseApproval required column(s) are missing:")
            for name in missing_columns:
                print(f"  - {name}")
            return 1

        approval_pk = tuple(
            inspector.get_pk_constraint(
                APPROVAL_TABLE, schema=settings.oracle_schema
            ).get("constrained_columns")
            or ()
        )
        case_pk = tuple(
            inspector.get_pk_constraint(
                CASE_TABLE, schema=settings.oracle_schema
            ).get("constrained_columns")
            or ()
        )
        if approval_pk != ("CaseApprovalId",):
            print(
                "REVIEW REQUIRED: CaseApproval primary key is "
                f"{approval_pk or '(none)'}, expected ('CaseApprovalId',)."
            )
            return 1

        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            approvals = Table(
                APPROVAL_TABLE,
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

            row_count = _count(
                connection, select(func.count()).select_from(approvals)
            )
            null_ids = _count(
                connection,
                _count_where(approvals, approvals.c.CaseApprovalId.is_(None)),
            )
            duplicate_groups, duplicate_excess = _duplicate_key_metrics(
                connection, approvals
            )
            non_null_case_refs = _count(
                connection,
                _count_where(approvals, approvals.c.CaseId.is_not(None)),
            )
            matched_case_refs = _count(
                connection,
                select(func.count()).select_from(
                    approvals.join(cases, approvals.c.CaseId == cases.c.CaseId)
                ),
            )
            unmatched_case_refs = non_null_case_refs - matched_case_refs
            left_join_rows = _count(
                connection,
                select(func.count()).select_from(
                    approvals.outerjoin(
                        cases, approvals.c.CaseId == cases.c.CaseId
                    )
                ),
            )

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(f"FAILED: CaseApproval read-only validation: {error}")
        return 1

    print("CaseApproval Oracle read-only validation")
    print(f"Schema: {settings.oracle_schema}")
    print(f"Rows: {row_count:,}")
    print(f"Declared primary key: {approval_pk}")
    print(f"Cases declared primary key: {case_pk}")
    print(f"NULL CaseApprovalId rows: {null_ids:,}")
    print(f"Duplicate key groups: {duplicate_groups:,}")
    print(f"Duplicate excess rows: {duplicate_excess:,}")
    print(f"Non-NULL CaseId references: {non_null_case_refs:,}")
    print(f"Matched Cases references: {matched_case_refs:,}")
    print(f"Unmatched Cases references: {unmatched_case_refs:,}")
    print(f"LEFT JOIN row count: {left_join_rows:,}")

    ready = (
        null_ids == 0
        and duplicate_groups == 0
        and duplicate_excess == 0
        and case_pk == ("CaseId",)
        and unmatched_case_refs == 0
        and left_join_rows == row_count
    )
    if ready:
        print(
            "PASS: CaseApproval key and Case relationship metrics are clean. "
            "Review UI/report semantics before enabling the join."
        )
        return 0

    print(
        "REVIEW REQUIRED: Keep CaseApproval-to-Cases disabled until all "
        "key/reference and row-preservation conditions pass."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
