"""Validate DirectionCases parent records and candidate references using aggregates only.

No DirectionCases business values are selected or displayed. Candidate references
are evidence only; this script does not enable search mappings or joins.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

DIRECTION_CASE_TABLE = "DirectionCases"
REQUIRED_COLUMNS = (
    "DirectionCaseId",
    "FileNo",
    "WPNo",
    "Title",
    "CourtOrderDate",
    "ComplianceDeadline",
    "ReceivedOn",
    "NatureOfCase",
    "DirectionTo",
    "ComplianceStatus",
    "Status",
    "CourtId",
    "TimeLimit",
    "ActionByOfficeId",
    "ActionBy",
    "ForwardedOn",
    "ForwardedDetails",
    "ConcernedOfficeRemarks",
    "ConnectedFileNo",
    "ComplianceDate",
    "SourceCaseId",
)
CANDIDATE_REFERENCES = (
    ("CourtId", "Courts", "CourtId"),
    ("ActionByOfficeId", "Offices", "OfficeId"),
    ("SourceCaseId", "Cases", "CaseId"),
)


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _count_where(table: Table, condition) -> int:
    return _count_placeholder(table, condition)


def _count_placeholder(table: Table, condition):
    return select(func.count()).select_from(table).where(condition)


def _key_metrics(connection, table: Table, column_name: str) -> tuple[int, int]:
    column = table.c[column_name]
    null_count = _count(
        connection,
        select(func.count()).select_from(table).where(column.is_(None)),
    )
    duplicate_groups = (
        select(column.label("duplicate_key"))
        .where(column.is_not(None))
        .group_by(column)
        .having(func.count() > 1)
        .subquery()
    )
    duplicate_count = _count(
        connection, select(func.count()).select_from(duplicate_groups)
    )
    return null_count, duplicate_count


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

    schema = settings.oracle_schema
    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=schema))
        required_tables = {
            DIRECTION_CASE_TABLE,
            *(target for _, target, _ in CANDIDATE_REFERENCES),
        }
        missing_tables = sorted(required_tables - available)
        if missing_tables:
            print("FAILED: Required exact-case Oracle table(s) are missing:")
            for name in missing_tables:
                print(f"  - {name}")
            return 1

        columns = {
            column["name"]
            for column in inspector.get_columns(
                DIRECTION_CASE_TABLE, schema=schema
            )
        }
        missing_columns = sorted(set(REQUIRED_COLUMNS) - columns)
        if missing_columns:
            print("FAILED: DirectionCases mapped column(s) are missing:")
            for name in missing_columns:
                print(f"  - {name}")
            return 1

        primary_key = tuple(
            inspector.get_pk_constraint(
                DIRECTION_CASE_TABLE, schema=schema
            ).get("constrained_columns")
            or ()
        )
        if primary_key != ("DirectionCaseId",):
            print(
                "REVIEW REQUIRED: DirectionCases declared primary key is "
                f"{primary_key or '(none)'}, expected ('DirectionCaseId',)."
            )
            return 1

        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            direction_cases = Table(
                DIRECTION_CASE_TABLE,
                metadata,
                schema=schema,
                autoload_with=connection,
            )
            row_count = _count(
                connection, select(func.count()).select_from(direction_cases)
            )
            null_ids, duplicate_ids = _key_metrics(
                connection, direction_cases, "DirectionCaseId"
            )

            reference_results = []
            for source_column, target_name, target_column in CANDIDATE_REFERENCES:
                target = Table(
                    target_name,
                    metadata,
                    schema=schema,
                    autoload_with=connection,
                )
                if target_column not in target.c:
                    reference_results.append(
                        (source_column, target_name, target_column, None, None, None, None)
                    )
                    continue

                non_null = _count(
                    connection,
                    _count_placeholder(
                        direction_cases,
                        direction_cases.c[source_column].is_not(None),
                    ),
                )
                matched = _count(
                    connection,
                    select(func.count(func.distinct(direction_cases.c.DirectionCaseId)))
                    .select_from(
                        direction_cases.join(
                            target,
                            direction_cases.c[source_column]
                            == target.c[target_column],
                        )
                    ),
                )
                target_nulls, target_duplicates = _key_metrics(
                    connection, target, target_column
                )
                reference_results.append(
                    (
                        source_column,
                        target_name,
                        target_column,
                        non_null,
                        matched,
                        target_nulls,
                        target_duplicates,
                    )
                )
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: DirectionCases read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS DirectionCases parent-table read-only validation")
    print("Aggregate counts only; no direction-case values are displayed.")
    print(f"DirectionCases rows: {row_count}")
    print(f"DirectionCaseId NULL rows: {null_ids}")
    print(f"DirectionCaseId duplicate groups: {duplicate_ids}")
    print(f"Declared primary key: {primary_key}")
    print("\nCANDIDATE REFERENCES (not approved joins)")
    for (
        source_column,
        target_name,
        target_column,
        non_null,
        matched,
        target_nulls,
        target_duplicates,
    ) in reference_results:
        if non_null is None:
            print(
                f"  {source_column} -> {target_name}.{target_column}: "
                "target column unavailable"
            )
            continue
        print(
            f"  {source_column} -> {target_name}.{target_column}: "
            f"non-null={non_null}, matched={matched}, "
            f"unmatched={non_null - matched}; "
            f"target NULL={target_nulls}, duplicate groups={target_duplicates}"
        )

    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "Validation evidence only; no search route, field exposure, or join "
        "was enabled."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
