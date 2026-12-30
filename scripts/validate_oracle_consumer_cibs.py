"""Validate Oracle consumer and CIBS identifiers/references using aggregates only.

No customer, contact, address, reference, deferment or payment values are
selected for display. This validation does not enable search mappings or joins.
"""

from sqlalchemy import MetaData, Table, exists, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CUSTOMERS = "tbl_customers"
CUSTOMER_STAGE = "tbl_customer_stage"
CUSTOMER_OLD = "tbl_customer_old"
DEFERMENTS = "tbl_cibs_deferments"
WITHDRAWALS = "tbl_cibs_defer_withdrawals"
CIBS_USERS = "tbl_cibs_users"
DEFER_SYNC = "tbl_cibs_defer_sync"

KEYS = {
    CUSTOMERS: "customerid",
    CUSTOMER_STAGE: "customerid",
    CUSTOMER_OLD: "CustomerId",
    DEFERMENTS: "doc_id",
    WITHDRAWALS: "doc_id",
    CIBS_USERS: "user_id",
    DEFER_SYNC: "run_id",
}

REFERENCES = (
    (DEFERMENTS, "cust_id", CUSTOMERS, "customerid"),
    (WITHDRAWALS, "cust_id", CUSTOMERS, "customerid"),
    (DEFERMENTS, "ro_user_id", CIBS_USERS, "user_id"),
    (DEFERMENTS, "ou_id", CIBS_USERS, "user_id"),
    (WITHDRAWALS, "user_id", CIBS_USERS, "user_id"),
)


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _key_metrics(connection, table: Table, column_name: str) -> tuple[int, int, int]:
    column = table.c[column_name]
    nulls = _count(
        connection,
        select(func.count()).select_from(table).where(column.is_(None)),
    )
    duplicates = (
        select(column.label("key_value"), (func.count() - 1).label("excess"))
        .where(column.is_not(None))
        .group_by(column)
        .having(func.count() > 1)
        .subquery()
    )
    groups = _count(
        connection, select(func.count()).select_from(duplicates)
    )
    excess = _count(
        connection,
        select(func.coalesce(func.sum(duplicates.c.excess), 0)),
    )
    return nulls, groups, excess


def _reference_metrics(
    connection,
    source: Table,
    source_column: str,
    target: Table,
    target_column: str,
) -> tuple[int, int, int, tuple[int, int, int]]:
    """Count source NULLs/matches without multiplying rows for duplicate targets."""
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
        select(1).select_from(target).where(target_key == source_key)
    )
    matched = _count(
        connection,
        select(func.count())
        .select_from(source)
        .where(source_key.is_not(None), target_match),
    )
    return source_nulls, non_null, matched, _key_metrics(
        connection, target, target_column
    )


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

    required = set(KEYS)
    required.update(target for _, _, target, _ in REFERENCES)

    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=settings.oracle_schema))
        missing = sorted(required - available)
        if missing:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing:
                print(f"  - {name}")
            return 1

        columns = {
            name: {
                column["name"]
                for column in inspector.get_columns(
                    name, schema=settings.oracle_schema
                )
            }
            for name in required
        }
        required_columns = {
            name: {key} for name, key in KEYS.items()
        }
        for source, source_column, target, target_column in REFERENCES:
            required_columns.setdefault(source, set()).add(source_column)
            required_columns.setdefault(target, set()).add(target_column)
        missing_columns = {
            name: sorted(expected - columns[name])
            for name, expected in required_columns.items()
            if expected - columns[name]
        }
        if missing_columns:
            print("REVIEW REQUIRED: Expected Oracle columns were not found.")
            for name, absent in missing_columns.items():
                print(f"  {name}: missing {', '.join(absent)}")
            return 1

        declared_pks = {
            name: tuple(
                inspector.get_pk_constraint(
                    name, schema=settings.oracle_schema
                ).get("constrained_columns")
                or ()
            )
            for name in KEYS
        }
        declared_fks = {
            name: len(
                inspector.get_foreign_keys(name, schema=settings.oracle_schema)
            )
            for name in required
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
                for name in required
            }
            row_counts = {
                name: _count(
                    connection, select(func.count()).select_from(tables[name])
                )
                for name in KEYS
            }
            key_results = {
                name: _key_metrics(connection, tables[name], key)
                for name, key in KEYS.items()
            }
            reference_results = {
                (source, source_column): _reference_metrics(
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
            "FAILED: Consumer / CIBS read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Consumer / CIBS read-only validation")
    print("Aggregate counts only; no customer or deferment values are displayed.")
    for name, key in KEYS.items():
        nulls, groups, excess = key_results[name]
        print(f"{name} rows: {row_counts[name]:,}")
        print(f"{name} declared PK: {declared_pks[name] or '(none)'}")
        print(
            f"{key} NULL/duplicate groups/excess: "
            f"{nulls:,}/{groups:,}/{excess:,}"
        )
        print(f"{name} declared FK constraints: {declared_fks[name]}")

    for source, source_column, target, target_column in REFERENCES:
        source_nulls, non_null, matched, target_metrics = reference_results[
            (source, source_column)
        ]
        target_nulls, duplicate_groups, duplicate_excess = target_metrics
        print(
            f"{source}.{source_column} -> {target}.{target_column}: "
            f"source NULLs={source_nulls:,}, non-null={non_null:,}, "
            f"matched={matched:,}, unmatched={non_null - matched:,}; "
            f"target NULLs/duplicate groups/excess="
            f"{target_nulls:,}/{duplicate_groups:,}/{duplicate_excess:,}"
        )

    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "Validation evidence only; it does not enable customer/CIBS search "
        "routes, sensitive-field handling, or joins."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
