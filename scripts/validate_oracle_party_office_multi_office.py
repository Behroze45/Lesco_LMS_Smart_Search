"""Validate Party Office Instructions and Multi Office Cases using aggregates only.

Only identifiers are used for key/reference checks. Instruction text, office
addresses, and other business values are never selected or displayed.
This validation does not enable search mappings or joins.
"""

from sqlalchemy import MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

PARTY_INSTRUCTIONS = "PartyOfficeInstructions"
MULTI_OFFICE_CASES = "MultiOfcCases"
OFFICE_ADDRESS = "OfficeAddress"
CASES = "Cases"

EXPECTED_PRIMARY_KEYS = {
    PARTY_INSTRUCTIONS: ("InstructionId",),
    MULTI_OFFICE_CASES: ("MultiOfcCaseId",),
}
EXPECTED_FOREIGN_KEYS = {
    PARTY_INSTRUCTIONS: {
        ("OfficeAddressId", OFFICE_ADDRESS, "OfficeAddressId")
    },
    MULTI_OFFICE_CASES: {
        ("CaseId", CASES, "CaseId"),
        ("OfficeAddressId", OFFICE_ADDRESS, "OfficeAddressId"),
    },
}


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _duplicate_metrics(
    connection, table: Table, columns: tuple[str, ...]
) -> tuple[int, int]:
    duplicate_query = (
        select(
            *(table.c[column] for column in columns),
            (func.count() - 1).label("duplicate_excess"),
        )
        .group_by(*(table.c[column] for column in columns))
        .having(func.count() > 1)
        .subquery()
    )
    groups = _count(
        connection, select(func.count()).select_from(duplicate_query)
    )
    excess = _count(
        connection,
        select(func.coalesce(func.sum(duplicate_query.c.duplicate_excess), 0)),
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
        select(func.count()).select_from(
            source.join(
                target,
                source.c[source_column] == target.c[target_column],
            )
        ),
    )
    return non_null, matched


def _declared_foreign_keys(inspector, table_name: str) -> set[tuple[str, str, str]]:
    relationships = set()
    for foreign_key in inspector.get_foreign_keys(
        table_name, schema=settings.oracle_schema
    ):
        constrained = tuple(foreign_key.get("constrained_columns") or ())
        referred = tuple(foreign_key.get("referred_columns") or ())
        referred_table = foreign_key.get("referred_table")
        if len(constrained) == 1 and len(referred) == 1 and referred_table:
            relationships.add((constrained[0], referred_table, referred[0]))
    return relationships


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
        PARTY_INSTRUCTIONS,
        MULTI_OFFICE_CASES,
        OFFICE_ADDRESS,
        CASES,
    }

    try:
        inspector = inspect(engine)
        available = set(
            inspector.get_table_names(schema=settings.oracle_schema)
        )
        missing = sorted(required_tables - available)
        if missing:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing:
                print(f"  - {name}")
            return 1

        expected_columns = {
            PARTY_INSTRUCTIONS: {"InstructionId", "OfficeAddressId", "InstructionText", "Status"},
            MULTI_OFFICE_CASES: {"MultiOfcCaseId", "CaseId", "OfficeAddressId"},
            OFFICE_ADDRESS: {"OfficeAddressId"},
            CASES: {"CaseId"},
        }
        actual_columns = {
            name: {
                column["name"]
                for column in inspector.get_columns(
                    name, schema=settings.oracle_schema
                )
            }
            for name in required_tables
        }
        missing_columns = {
            name: sorted(columns - actual_columns[name])
            for name, columns in expected_columns.items()
            if columns - actual_columns[name]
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
            for name in (PARTY_INSTRUCTIONS, MULTI_OFFICE_CASES)
        }
        declared_fks = {
            name: _declared_foreign_keys(inspector, name)
            for name in EXPECTED_FOREIGN_KEYS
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
            row_counts = {
                name: _count(
                    connection,
                    select(func.count()).select_from(tables[name]),
                )
                for name in (PARTY_INSTRUCTIONS, MULTI_OFFICE_CASES)
            }
            pk_metrics = {
                name: _duplicate_metrics(
                    connection, tables[name], EXPECTED_PRIMARY_KEYS[name]
                )
                for name in EXPECTED_PRIMARY_KEYS
            }
            references = {
                (source, source_column): _reference_metrics(
                    connection,
                    tables[source],
                    source_column,
                    tables[target],
                    target_column,
                )
                for source, source_column, target, target_column in (
                    (
                        PARTY_INSTRUCTIONS,
                        "OfficeAddressId",
                        OFFICE_ADDRESS,
                        "OfficeAddressId",
                    ),
                    (
                        MULTI_OFFICE_CASES,
                        "CaseId",
                        CASES,
                        "CaseId",
                    ),
                    (
                        MULTI_OFFICE_CASES,
                        "OfficeAddressId",
                        OFFICE_ADDRESS,
                        "OfficeAddressId",
                    ),
                )
            }

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Party Office / Multi Office read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Party Office / Multi Office read-only validation")
    print("Aggregate counts only; instruction text and office addresses are not displayed.")
    for table_name in (PARTY_INSTRUCTIONS, MULTI_OFFICE_CASES):
        expected_pk = EXPECTED_PRIMARY_KEYS[table_name]
        actual_pk = declared_pks[table_name]
        print(f"{table_name} rows: {row_counts[table_name]}")
        print(f"{table_name} declared PK: {actual_pk or '(none)'}")
        print(
            f"{table_name} expected PK matches declared: "
            f"{actual_pk == expected_pk}"
        )
        groups, excess = pk_metrics[table_name]
        print(f"{expected_pk[0]} duplicate groups/excess: {groups}/{excess}")
        expected_fks = EXPECTED_FOREIGN_KEYS[table_name]
        actual_fks = declared_fks[table_name]
        print(
            f"{table_name} expected FK constraints present: "
            f"{expected_fks.issubset(actual_fks)}"
        )
        for source_column, target_table, target_column in sorted(expected_fks):
            non_null, matched = references[(table_name, source_column)]
            print(
                f"{source_column} -> {target_table}.{target_column}: "
                f"non-null={non_null}, matched={matched}, "
                f"unmatched={non_null - matched}"
            )

    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "Validation evidence only; it does not enable Party Office or "
        "Multi Office search routes, field exposure, or joins."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
