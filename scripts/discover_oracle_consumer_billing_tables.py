"""Discover consumer and billing Oracle tables using aggregate counts only.

Matches exact Oracle object names containing customer, billing, meter, payment,
reference, reading, deferment, or CIBS terms. No business columns are selected.
This is discovery evidence only and does not enable search mappings or joins.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

NAME_TERMS = (
    "CUSTOMER",
    "BILL",
    "METER",
    "PAYMENT",
    "REFERENCE",
    "READING",
    "DEFER",
    "CIBS",
)


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this discovery."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        inspector = inspect(engine)
        available = sorted(
            inspector.get_table_names(schema=settings.oracle_schema)
        )
        matches = [
            name
            for name in available
            if any(term in name.upper() for term in NAME_TERMS)
        ]

        enable_read_only_transactions(engine)
        metadata = MetaData()
        counts: dict[str, int] = {}
        with engine.connect() as connection, connection.begin():
            for name in matches:
                table = Table(
                    name,
                    metadata,
                    schema=settings.oracle_schema,
                    autoload_with=connection,
                )
                counts[name] = int(
                    connection.execute(
                        select(func.count()).select_from(table)
                    ).scalar_one()
                )

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Consumer / Billing table discovery failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Consumer / Billing table discovery")
    print("Matching Oracle object names and aggregate row counts only.")
    print(f"Oracle tables inspected by name: {len(available)}")
    print(f"Matching tables: {len(matches)}")
    for name in matches:
        print(f"{name}: {counts[name]:,}")

    print("No business values or personal data were selected or displayed.")
    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "Discovery only; it does not enable any entity, field, search route, "
        "or join."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
