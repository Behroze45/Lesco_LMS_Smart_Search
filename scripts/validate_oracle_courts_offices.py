"""Validate Courts, Offices, and OfficeAddress metadata using aggregates only.

The mixed-case Oracle objects are inspected by their exact names. This script
does not infer relationships from similarly named uppercase legacy tables.
No office names, addresses, or other business values are selected or printed.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CANDIDATE_KEYS = {
    "Courts": "CourtId",
    "Offices": "OfficeId",
    "OfficeAddress": "OfficeAddressId",
}


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _key_metrics(connection, table: Table, column_name: str) -> tuple[int, int, int]:
    column = table.c[column_name]
    null_count = _count(
        connection,
        select(func.count()).select_from(table).where(column.is_(None)),
    )
    duplicate_groups_query = (
        select(column)
        .group_by(column)
        .having(func.count() > 1)
        .subquery()
    )
    duplicate_groups = _count(
        connection,
        select(func.count()).select_from(duplicate_groups_query),
    )
    duplicate_excess_query = (
        select((func.count() - 1).label("duplicate_excess"))
        .select_from(table)
        .where(column.is_not(None))
        .group_by(column)
        .having(func.count() > 1)
        .subquery()
    )
    duplicate_excess = _count(
        connection,
        select(
            func.coalesce(func.sum(duplicate_excess_query.c.duplicate_excess), 0)
        ),
    )
    return null_count, duplicate_groups, duplicate_excess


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
        available = set(
            inspector.get_table_names(schema=settings.oracle_schema)
        )
        missing = sorted(set(CANDIDATE_KEYS) - available)
        if missing:
            print("FAILED: Required exact-case Oracle table(s) are missing:")
            for name in missing:
                print(f"  - {name}")
            return 1

        declared_pks = {
            name: tuple(
                inspector.get_pk_constraint(
                    name, schema=settings.oracle_schema
                ).get("constrained_columns")
                or ()
            )
            for name in CANDIDATE_KEYS
        }
        declared_fks = {
            name: inspector.get_foreign_keys(
                name, schema=settings.oracle_schema
            )
            for name in CANDIDATE_KEYS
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
                for name in CANDIDATE_KEYS
            }
            missing_columns = {
                name: key
                for name, key in CANDIDATE_KEYS.items()
                if key not in tables[name].c
            }
            if missing_columns:
                print("FAILED: Expected identifier columns are missing:")
                for name, key in missing_columns.items():
                    print(f"  {name}: {key}")
                return 1

            row_counts = {
                name: _count(
                    connection,
                    select(func.count()).select_from(tables[name]),
                )
                for name in CANDIDATE_KEYS
            }
            metrics = {
                name: _key_metrics(connection, tables[name], key)
                for name, key in CANDIDATE_KEYS.items()
            }

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Courts / Offices read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Courts / Offices read-only validation")
    print("Aggregate counts only; office names and addresses are not displayed.")
    for name, key in CANDIDATE_KEYS.items():
        null_count, duplicate_groups, duplicate_excess = metrics[name]
        declared_pk = declared_pks[name]
        print(f"{name} rows: {row_counts[name]}")
        print(f"{name} declared PK: {declared_pk or '(none)'}")
        print(f"{key} null rows: {null_count}")
        print(
            f"{key} duplicate groups/excess: "
            f"{duplicate_groups}/{duplicate_excess}"
        )
        print(
            f"{name} candidate key data quality: "
            f"{null_count == 0 and duplicate_groups == 0}"
        )
        print(f"{name} declared FK constraints: {len(declared_fks[name])}")

    print(
        "Uppercase COURTS and other similarly named objects were not used "
        "as substitutes for these exact-case tables."
    )
    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "Validation evidence only; it does not enable search routes, field "
        "exposure, or joins."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
