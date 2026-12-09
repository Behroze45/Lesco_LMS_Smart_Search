"""Inspect likely LMS billing sources and candidate keys using Oracle metadata only.

No business rows or values are selected. This script does not enable mappings,
search routes, field exposure, or joins.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

CANDIDATE_TABLES = (
    "query_file_information",
    "tbl_customers",
    "tbl_customer_stage",
    "tbl_customer_old",
    "customers",
    "operation_units",
    "tbl_md_operationunits",
    "tbl_cibs_deferments",
    "tbl_cibs_defer_withdrawals",
    "Cases",
    "cases",
    "Cases_History",
    "cases_history",
)

DOMAIN_TERMS = (
    "METER", "READING", "KWH", "CONSUMPTION", "BILL", "BILLING",
    "BILLCYC", "CYCLE", "TARIFF", "PAYMENT", "PAID", "AMOUNT",
    "ARREAR", "BALANCE", "DEMAND", "DUE", "REFERENCE", "REFERENCENO",
    "REFNO", "CUSTOMER", "CUST", "ACCOUNT", "SANCTIONEDLOAD",
    "FEEDER", "GRID", "SUBDIV", "DIVISION", "CIRCLE", "REGION",
    "CONNECTION", "INSTALLMENT", "COLLECTION", "ADJUST", "DEFER",
    "WITHDRAW", "PRESENT", "PREVIOUS", "CURRENT", "UNITS",
)


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this metadata inspection."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine

    try:
        inspector = inspect(engine)
        available = set(
            inspector.get_table_names(schema=settings.oracle_schema)
        )
        found = [name for name in CANDIDATE_TABLES if name in available]
        missing = [name for name in CANDIDATE_TABLES if name not in available]
        metadata = {}
        for name in found:
            columns = inspector.get_columns(
                name, schema=settings.oracle_schema
            )
            primary_key = tuple(
                inspector.get_pk_constraint(
                    name, schema=settings.oracle_schema
                ).get("constrained_columns")
                or ()
            )
            unique_constraints = inspector.get_unique_constraints(
                name, schema=settings.oracle_schema
            )
            indexes = inspector.get_indexes(
                name, schema=settings.oracle_schema
            )
            foreign_keys = inspector.get_foreign_keys(
                name, schema=settings.oracle_schema
            )
            metadata[name] = (
                columns,
                primary_key,
                unique_constraints,
                indexes,
                foreign_keys,
            )

        domain_matches = []
        for name in sorted(available):
            columns = inspector.get_columns(
                name, schema=settings.oracle_schema
            )
            matches = [
                column["name"]
                for column in columns
                if any(
                    term in column["name"].upper()
                    for term in DOMAIN_TERMS
                )
            ]
            if matches and name not in found:
                domain_matches.append((name, matches))
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Billing candidate metadata inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS billing candidate metadata and key inspection")
    print("Metadata only; no business rows, values, or aggregate scans.")
    print(f"Candidate tables found: {len(found)} / {len(CANDIDATE_TABLES)}")

    for name in found:
        columns, primary_key, unique_constraints, indexes, foreign_keys = (
            metadata[name]
        )
        print(f"\nTABLE: {name}")
        print(f"  PRIMARY KEY: {primary_key or '(none)'}")
        for column in columns:
            print(
                f"  COLUMN: {column['name']} | {column['type']} | "
                f"nullable={column['nullable']}"
            )
        if unique_constraints:
            for constraint in unique_constraints:
                print(
                    "  UNIQUE CONSTRAINT: "
                    f"{constraint.get('name')} | "
                    f"{tuple(constraint.get('column_names') or ())}"
                )
        else:
            print("  UNIQUE CONSTRAINTS: (none declared)")
        if indexes:
            for index in indexes:
                print(
                    "  INDEX: "
                    f"{index.get('name')} | "
                    f"columns={tuple(index.get('column_names') or ())} | "
                    f"unique={index.get('unique', False)}"
                )
        else:
            print("  INDEXES: (none reported)")
        if foreign_keys:
            for foreign_key in foreign_keys:
                print(
                    "  FOREIGN KEY: "
                    f"{tuple(foreign_key.get('constrained_columns') or ())} "
                    f"-> {foreign_key.get('referred_table')}."
                    f"{tuple(foreign_key.get('referred_columns') or ())}"
                )
        else:
            print("  FOREIGN KEYS: (none declared)")

    print("\nOther tables with domain-specific column names:")
    for name, columns in domain_matches:
        print(f"  {name}: {', '.join(columns)}")
    if missing:
        print(f"\nCANDIDATE TABLES NOT FOUND: {', '.join(missing)}")
    print("\nNo search routes, fields, or joins were enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
