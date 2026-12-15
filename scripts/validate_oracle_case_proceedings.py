"""Validate Cases -> CaseProceeding using read-only aggregate checks only.

No case identifiers, case numbers, comments, or proceeding business values are
selected or displayed. This validates the child-to-parent key and fan-out
assumptions; it does not enable the relationship in the search registry.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CASE_TABLE = "Cases"
PROCEEDING_TABLE = "CaseProceeding"
CASE_ID = "CaseId"
PROCEEDING_CASE_ID = "CaseId"
PROCEEDING_ID = "CaseProceedingId"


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
        missing_tables = sorted({CASE_TABLE, PROCEEDING_TABLE} - available)
        if missing_tables:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing_tables:
                print(f"  - {name}")
            return 1

        expected_columns = {
            CASE_TABLE: {CASE_ID},
            PROCEEDING_TABLE: {PROCEEDING_ID, PROCEEDING_CASE_ID},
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
            proceedings = Table(
                PROCEEDING_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )

            case_rows = _count(
                connection, select(func.count()).select_from(cases)
            )
            proceeding_rows = _count(
                connection, select(func.count()).select_from(proceedings)
            )
            case_null_ids = _count(
                connection,
                select(func.count()).select_from(cases).where(
                    cases.c[CASE_ID].is_(None)
                ),
            )
            proceeding_null_ids = _count(
                connection,
                select(func.count()).select_from(proceedings).where(
                    proceedings.c[PROCEEDING_ID].is_(None)
                ),
            )
            proceeding_null_case_refs = _count(
                connection,
                select(func.count()).select_from(proceedings).where(
                    proceedings.c[PROCEEDING_CASE_ID].is_(None)
                ),
            )
            proceeding_id_duplicates = _duplicate_metrics(
                connection, proceedings, PROCEEDING_ID
            )
            non_null_case_refs = proceeding_rows - proceeding_null_case_refs
            matched_proceedings = _count(
                connection,
                select(func.count()).select_from(
                    proceedings.join(
                        cases,
                        proceedings.c[PROCEEDING_CASE_ID] == cases.c[CASE_ID],
                    )
                ).where(proceedings.c[PROCEEDING_CASE_ID].is_not(None)),
            )
            unmatched_proceedings = non_null_case_refs - matched_proceedings
            inner_join_rows = _count(
                connection,
                select(func.count()).select_from(
                    cases.join(
                        proceedings,
                        cases.c[CASE_ID] == proceedings.c[PROCEEDING_CASE_ID],
                    )
                ),
            )
            cases_with_proceedings = _count(
                connection,
                select(func.count()).select_from(
                    select(cases.c[CASE_ID])
                    .where(
                        select(proceedings.c[PROCEEDING_CASE_ID])
                        .where(
                            proceedings.c[PROCEEDING_CASE_ID] == cases.c[CASE_ID]
                        )
                        .exists()
                    )
                    .subquery()
                ),
            )
            cases_without_proceedings = case_rows - cases_with_proceedings

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Case-Proceeding read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Case-Proceeding read-only relationship validation")
    print("Aggregate counts only; no case or proceeding business values displayed.")
    print(f"Cases rows: {case_rows}")
    print(f"Cases.CaseId declared PK: {declared_case_pk}")
    print(f"Cases.CaseId NULL rows: {case_null_ids}")
    print(f"CaseProceeding rows: {proceeding_rows}")
    print(f"CaseProceeding.CaseProceedingId NULL rows: {proceeding_null_ids}")
    print(
        "CaseProceeding.CaseProceedingId duplicate groups/excess: "
        f"{proceeding_id_duplicates[0]}/{proceeding_id_duplicates[1]}"
    )
    print(f"CaseProceeding.CaseId NULL references: {proceeding_null_case_refs}")
    print(f"Non-null proceeding-to-case references: {non_null_case_refs}")
    print(f"Matched proceeding references: {matched_proceedings}")
    print(f"Unmatched proceeding references: {unmatched_proceedings}")
    print(f"INNER JOIN result rows: {inner_join_rows}")
    print(f"Cases with proceedings: {cases_with_proceedings}")
    print(f"Cases without proceedings: {cases_without_proceedings}")

    valid = (
        case_null_ids == 0
        and proceeding_null_ids == 0
        and proceeding_id_duplicates == (0, 0)
        and proceeding_null_case_refs == 0
        and matched_proceedings == non_null_case_refs
        and unmatched_proceedings == 0
        and inner_join_rows == matched_proceedings
        and cases_with_proceedings + cases_without_proceedings == case_rows
    )
    if not valid:
        print("REVIEW REQUIRED: One or more relationship integrity checks failed.")
        print("The relationship must remain unapproved.")
        return 1

    print("PASS: CaseProceedingId is non-null and unique.")
    print("PASS: Every proceeding references an existing Cases row.")
    print("PASS: INNER JOIN returns exactly one row per proceeding.")
    print("PASS: Parent cases with and without proceedings are accounted for.")
    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "Validation evidence only; this script does not approve or enable "
        "the Case-Proceeding search relationship."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
