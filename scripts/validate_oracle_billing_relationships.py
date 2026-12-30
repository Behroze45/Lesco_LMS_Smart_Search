"""Validate candidate LMS billing, customer and CIBS relationships read-only.

Only aggregate counts are returned. No customer, case, payment, address,
reference-number or document values are selected or displayed. This script
does not enable search mappings, field exposure, or joins.
"""

from sqlalchemy import MetaData, Table, exists, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

REFERENCES = (
    ("Cases", "CustomerId", "tbl_customers", "customerid"),
    ("Cases", "ReferenceNo", "tbl_customers", "referenceno"),
    ("query_file_information", "case_id", "Cases", "CaseId"),
    ("query_file_information", "reference_no", "tbl_customers", "referenceno"),
    (
        "tbl_cibs_defer_withdrawals",
        "parent_doc_id",
        "tbl_cibs_deferments",
        "doc_id",
    ),
    ("tbl_cibs_deferments", "ou_id", "operation_units", "ou_id"),
    ("tbl_cibs_deferments", "ou_id", "tbl_md_operationunits", "ou_id"),
    ("Cases_History", "CaseId", "Cases", "CaseId"),
    ("cases_history", "caseid", "cases", "caseid"),
)

CANDIDATE_KEYS = (
    ("query_file_information", "case_id"),
    ("query_file_information", "reference_no"),
    ("Cases", "CustomerId"),
    ("Cases", "ReferenceNo"),
    ("tbl_customers", "referenceno"),
    ("tbl_cibs_defer_withdrawals", "parent_doc_id"),
    ("tbl_cibs_deferments", "ou_id"),
    ("Cases_History", "CaseId"),
    ("cases_history", "caseid"),
)


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _key_metrics(
    connection, table: Table, column_name: str
) -> tuple[int, int, int]:
    """Return NULL rows and duplicate-key groups/excess for a candidate key."""
    column = table.c[column_name]
    null_rows = _count(
        connection,
        select(func.count()).select_from(table).where(column.is_(None)),
    )
    duplicates = (
        select(
            column.label("duplicate_key"),
            (func.count() - 1).label("duplicate_excess"),
        )
        .where(column.is_not(None))
        .group_by(column)
        .having(func.count() > 1)
        .subquery()
    )
    groups = _count(connection, select(func.count()).select_from(duplicates))
    excess = _count(
        connection,
        select(func.coalesce(func.sum(duplicates.c.duplicate_excess), 0)),
    )
    return null_rows, groups, excess


def _reference_metrics(
    connection,
    source: Table,
    source_column: str,
    target: Table,
    target_column: str,
) -> tuple[int, int, int, tuple[int, int, int]]:
    source_key = source.c[source_column]
    target_key = target.c[target_column]
    source_nulls = _count(
        connection,
        select(func.count()).select_from(source).where(source_key.is_(None)),
    )
    non_null = _count(
        connection,
        select(func.count()).select_from(source).where(source_key.is_not(None)),
    )
    target_match = exists(
        select(1)
        .select_from(target)
        .where(target_key == source_key)
    )
    matched = _count(
        connection,
        select(func.count())
        .select_from(source)
        .where(source_key.is_not(None), target_match),
    )
    target_duplicates = _key_metrics(connection, target, target_column)
    return source_nulls, non_null, matched, target_duplicates


def _required_columns() -> dict[str, set[str]]:
    """Return every source and target column needed by the relationship audit."""
    required: dict[str, set[str]] = {}
    for table_name, column_name in CANDIDATE_KEYS:
        required.setdefault(table_name, set()).add(column_name)
    for source, source_column, target, target_column in REFERENCES:
        required.setdefault(source, set()).add(source_column)
        required.setdefault(target, set()).add(target_column)
    return required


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

    required_tables = {
        table_name
        for table_name, _ in CANDIDATE_KEYS
    }
    required_tables.update(
        table_name
        for source, _, target, _ in REFERENCES
        for table_name in (source, target)
    )
    required_columns = _required_columns()

    try:
        inspector = inspect(engine)
        available = set(
            inspector.get_table_names(schema=settings.oracle_schema)
        )
        missing_tables = sorted(required_tables - available)
        if missing_tables:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing_tables:
                print(f"  - {name}")
            return 1

        available_columns = {
            name: {
                column["name"]
                for column in inspector.get_columns(
                    name, schema=settings.oracle_schema
                )
            }
            for name in required_tables
        }
        missing_columns = {
            name: sorted(expected - available_columns[name])
            for name, expected in required_columns.items()
            if expected - available_columns[name]
        }
        if missing_columns:
            print("REVIEW REQUIRED: Expected Oracle columns were not found.")
            for name, columns in missing_columns.items():
                print(f"  {name}: missing {', '.join(columns)}")
            return 1

        declared_pks = {
            name: tuple(
                inspector.get_pk_constraint(
                    name, schema=settings.oracle_schema
                ).get("constrained_columns")
                or ()
            )
            for name in required_tables
        }
        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            tables = {
                name: Table(
                    name,
                    metadata,
                    schema=settings.oracle_schema,
                    autoload_with=connection,
                )
                for name in required_tables
            }
            key_results = {
                (name, column): _key_metrics(
                    connection, tables[name], column
                )
                for name, column in CANDIDATE_KEYS
            }
            reference_results = {
                (source, source_column, target, target_column): _reference_metrics(
                    connection,
                    tables[source],
                    source_column,
                    tables[target],
                    target_column,
                )
                for source, source_column, target, target_column in REFERENCES
            }
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Billing relationship validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS billing/customer/CIBS relationship validation")
    print("Aggregate counts only; no business values are displayed.")
    print("Declared primary keys:")
    for name in sorted(required_tables):
        print(f"  {name}: {declared_pks[name] or '(none)'}")

    print("\nCandidate key NULL / duplicate checks (NULL rows / groups / excess):")
    for name, column in CANDIDATE_KEYS:
        null_rows, groups, excess = key_results[(name, column)]
        print(
            f"  {name}.{column}: {null_rows:,} / {groups:,} / {excess:,}"
        )

    print("\nCandidate reference coverage:")
    for source, source_column, target, target_column in REFERENCES:
        source_nulls, non_null, matched, target_duplicates = reference_results[
            (source, source_column, target, target_column)
        ]
        null_rows, groups, excess = target_duplicates
        print(
            f"  {source}.{source_column} -> {target}.{target_column}: "
            f"source NULLs={source_nulls:,}, non-null={non_null:,}, "
            f"matched={matched:,}, unmatched={non_null - matched:,}; "
            f"target NULLs/duplicate groups/excess={null_rows:,}/{groups:,}/{excess:,}"
        )

    print("\nRead-only transaction guard was enabled; no writes were attempted.")
    print(
        "Evidence only: no search mappings, user field access, LLM exposure, "
        "or joins were enabled."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
