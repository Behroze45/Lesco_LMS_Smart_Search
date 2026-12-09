"""Validate populated Court Clerk lookup references using aggregate queries only.

No clerk names, mobile numbers, addresses, or other business values are
selected for display or persisted. This validation does not enable mappings.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CLERK_TABLE = "TBL_CourtClerk"
DESIGNATION_TABLE = "TBL_CourtClerkDesignation"
OFFICE_ADDRESS_TABLE = "OfficeAddress"
CLERK_ID = "CourtClerkId"
CLERK_DESIGNATION_ID = "DesignationId"
DESIGNATION_ID = "CourtClerkDesignationId"
OFFICE_ADDRESS_ID = "OfficeAddressId"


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
    groups = _count(
        connection, select(func.count()).select_from(duplicates)
    )
    excess = _count(
        connection,
        select(func.coalesce(func.sum(duplicates.c.duplicate_excess), 0)),
    )
    return groups, excess


def _reference_metrics(
    connection,
    source: Table,
    source_column: str,
    target: Table,
    target_column: str,
) -> tuple[int, int]:
    non_null = _count(
        connection,
        select(func.count())
        .select_from(source)
        .where(source.c[source_column].is_not(None)),
    )
    matched = _count(
        connection,
        select(func.count())
        .select_from(
            source.join(
                target,
                source.c[source_column] == target.c[target_column],
            )
        ),
    )
    return non_null, matched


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
        required = {CLERK_TABLE, DESIGNATION_TABLE, OFFICE_ADDRESS_TABLE}
        missing = sorted(required - available)
        if missing:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing:
                print(f"  - {name}")
            return 1

        column_sets = {
            name: {
                column["name"]
                for column in inspector.get_columns(
                    name, schema=settings.oracle_schema
                )
            }
            for name in required
        }
        expected = {
            CLERK_TABLE: {CLERK_ID, CLERK_DESIGNATION_ID, OFFICE_ADDRESS_ID},
            DESIGNATION_TABLE: {DESIGNATION_ID},
            OFFICE_ADDRESS_TABLE: {OFFICE_ADDRESS_ID},
        }
        missing_columns = {
            name: sorted(columns - column_sets[name])
            for name, columns in expected.items()
            if columns - column_sets[name]
        }
        if missing_columns:
            print("REVIEW REQUIRED: Expected reference columns were not found.")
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
            for name in required
        }

        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            clerk = Table(
                CLERK_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )
            designations = Table(
                DESIGNATION_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )
            office_addresses = Table(
                OFFICE_ADDRESS_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )

            clerk_rows = _count(
                connection, select(func.count()).select_from(clerk)
            )
            null_clerk_ids = _count(
                connection,
                select(func.count())
                .select_from(clerk)
                .where(clerk.c[CLERK_ID].is_(None)),
            )
            clerk_duplicates = _duplicate_metrics(
                connection, clerk, CLERK_ID
            )
            designation_duplicates = _duplicate_metrics(
                connection, designations, DESIGNATION_ID
            )
            office_address_duplicates = _duplicate_metrics(
                connection, office_addresses, OFFICE_ADDRESS_ID
            )
            designation_reference = _reference_metrics(
                connection,
                clerk,
                CLERK_DESIGNATION_ID,
                designations,
                DESIGNATION_ID,
            )
            office_address_reference = _reference_metrics(
                connection,
                clerk,
                OFFICE_ADDRESS_ID,
                office_addresses,
                OFFICE_ADDRESS_ID,
            )

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Court Clerk read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Court Clerk read-only validation")
    print("Aggregate counts only; no clerk or address details displayed.")
    print(f"Court Clerk rows: {clerk_rows}")
    print(f"CourtClerkId declared PK: {declared_pks[CLERK_TABLE] or '(none)'}")
    print(f"CourtClerkId NULL rows: {null_clerk_ids}")
    print(
        "CourtClerkId duplicate groups/excess: "
        f"{clerk_duplicates[0]}/{clerk_duplicates[1]}"
    )
    print(
        "Designation table declared PK: "
        f"{declared_pks[DESIGNATION_TABLE] or '(none)'}"
    )
    print(
        "DesignationId duplicate groups/excess: "
        f"{designation_duplicates[0]}/{designation_duplicates[1]}"
    )
    print(
        "OfficeAddress table declared PK: "
        f"{declared_pks[OFFICE_ADDRESS_TABLE] or '(none)'}"
    )
    print(
        "OfficeAddressId duplicate groups/excess: "
        f"{office_address_duplicates[0]}/{office_address_duplicates[1]}"
    )
    for label, metrics in (
        ("DesignationId", designation_reference),
        ("OfficeAddressId", office_address_reference),
    ):
        non_null, matched = metrics
        print(
            f"{label}: non-null={non_null}, matched={matched}, "
            f"unmatched={non_null - matched}"
        )
    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "Validation evidence only; it does not enable Court Clerk search, "
        "field exposure, or joins."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
