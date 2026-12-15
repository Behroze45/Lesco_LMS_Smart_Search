"""Validate the Cases -> AdvocateInformation relationship using aggregates only.

No case numbers, advocate names, contact details, or other business values are
selected or displayed. The script validates join cardinality and LEFT OUTER
JOIN preservation; it does not enable the relationship in the search registry.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CASE_TABLE = "Cases"
ADVOCATE_TABLE = "AdvocateInformation"
CASE_ID = "CaseId"
CASE_ADVOCATE_ID = "AdvocateId"
ADVOCATE_ID = "AdvocateId"
ADVOCATE_NAME = "AdvocateName"


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _duplicate_metrics(connection, table: Table, column_name: str) -> tuple[int, int]:
    duplicates = (
        select(
            table.c[column_name].label("duplicate_key"),
            (func.count() - 1).label("duplicate_excess"),
        )
        .where(table.c[column_name].is_not(None))
        .group_by(table.c[column_name])
        .having(func.count() > 1)
        .subquery()
    )
    groups = _count(connection, select(func.count()).select_from(duplicates))
    excess = _count(
        connection,
        select(func.coalesce(func.sum(duplicates.c.duplicate_excess), 0)),
    )
    return groups, excess


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this validation."
        )
        return 2
    if not settings.oracle_schema:
        print("ERROR: ORACLE_SCHEMA must identify the read-only LMS schema.")
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=settings.oracle_schema))
        missing_tables = sorted({CASE_TABLE, ADVOCATE_TABLE} - available)
        if missing_tables:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing_tables:
                print(f"  - {name}")
            return 1

        expected_columns = {
            CASE_TABLE: {CASE_ID, CASE_ADVOCATE_ID},
            ADVOCATE_TABLE: {ADVOCATE_ID, ADVOCATE_NAME},
        }
        missing_columns = {}
        for table_name, expected in expected_columns.items():
            actual = {
                column["name"]
                for column in inspector.get_columns(
                    table_name, schema=settings.oracle_schema
                )
            }
            if expected - actual:
                missing_columns[table_name] = sorted(expected - actual)
        if missing_columns:
            print("FAILED: Required relationship columns are missing:")
            for table_name, columns in missing_columns.items():
                print(f"  {table_name}: {', '.join(columns)}")
            return 1

        declared_case_pk = tuple(
            inspector.get_pk_constraint(
                CASE_TABLE, schema=settings.oracle_schema
            ).get("constrained_columns")
            or ()
        )
        if declared_case_pk != (CASE_ID,):
            print(
                "REVIEW REQUIRED: Cases declared primary key is "
                f"{declared_case_pk or '(none)'}, expected ('{CASE_ID}',)."
            )
            return 1

        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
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

            case_rows = _count(
                connection, select(func.count()).select_from(cases)
            )
            case_null_ids = _count(
                connection,
                select(func.count())
                .select_from(cases)
                .where(cases.c[CASE_ID].is_(None)),
            )
            case_advocate_non_null = _count(
                connection,
                select(func.count())
                .select_from(cases)
                .where(cases.c[CASE_ADVOCATE_ID].is_not(None)),
            )
            advocate_null_ids = _count(
                connection,
                select(func.count())
                .select_from(advocates)
                .where(advocates.c[ADVOCATE_ID].is_(None)),
            )
            advocate_rows = _count(
                connection, select(func.count()).select_from(advocates)
            )
            advocate_duplicates = _duplicate_metrics(
                connection, advocates, ADVOCATE_ID
            )

            matched_cases = _count(
                connection,
                select(func.count())
                .select_from(
                    cases.join(
                        advocates,
                        cases.c[CASE_ADVOCATE_ID] == advocates.c[ADVOCATE_ID],
                    )
                )
                .where(cases.c[CASE_ADVOCATE_ID].is_not(None)),
            )
            left_join_rows = _count(
                connection,
                select(func.count()).select_from(
                    cases.outerjoin(
                        advocates,
                        cases.c[CASE_ADVOCATE_ID] == advocates.c[ADVOCATE_ID],
                    )
                ),
            )
            unmatched_cases = case_advocate_non_null - matched_cases

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Case-Advocate read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Case-Advocate read-only relationship validation")
    print("Aggregate counts only; no case or advocate business values displayed.")
    print(f"Cases rows: {case_rows}")
    print(f"Cases.CaseId declared PK: {declared_case_pk}")
    print(f"Cases.CaseId NULL rows: {case_null_ids}")
    print(f"AdvocateInformation rows: {advocate_rows}")
    print(f"AdvocateInformation.AdvocateId NULL rows: {advocate_null_ids}")
    print(
        "AdvocateInformation.AdvocateId duplicate groups/excess: "
        f"{advocate_duplicates[0]}/{advocate_duplicates[1]}"
    )
    print(f"Cases.AdvocateId non-null references: {case_advocate_non_null}")
    print(f"Matched case references: {matched_cases}")
    print(f"Unmatched non-null case references: {unmatched_cases}")
    print(f"LEFT OUTER JOIN result rows: {left_join_rows}")

    valid = (
        case_null_ids == 0
        and advocate_duplicates == (0, 0)
        and matched_cases + unmatched_cases == case_advocate_non_null
        and left_join_rows == case_rows
    )
    if not valid:
        print("REVIEW REQUIRED: One or more relationship integrity checks failed.")
        print("The relationship must remain unapproved.")
        return 1

    print("PASS: AdvocateId is unique on the advocate side.")
    print("PASS: Every non-null case reference is either matched or unmatched.")
    print("PASS: LEFT OUTER JOIN preserves every Cases row.")
    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "Validation evidence only; this script does not approve or enable "
        "the Case-Advocate search relationship."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
