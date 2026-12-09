"""Inspect consumer and CIBS table metadata without reading business rows.

Prints exact object names, column names/types/nullability, declared primary
keys, foreign keys, and unique constraints. No customer, billing, meter,
payment, or deferment values are selected or displayed.
"""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

TABLES = (
    "AdvocatePayments",
    "customers",
    "tbl_cibs_defer_sync",
    "tbl_cibs_defer_withdrawals",
    "tbl_cibs_deferments",
    "tbl_cibs_users",
    "tbl_customer_old",
    "tbl_customer_stage",
    "tbl_customers",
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
        missing = [name for name in TABLES if name not in available]

        print("LESCO LMS Consumer / CIBS metadata inspection")
        print("Metadata only; no business rows or personal data are selected.")
        for name in TABLES:
            if name not in available:
                print(f"\n{name}: MISSING")
                continue

            print(f"\nTABLE: {name}")
            columns = inspector.get_columns(
                name, schema=settings.oracle_schema
            )
            for column in columns:
                print(
                    "  COLUMN "
                    f"{column['name']} | {column['type']} | "
                    f"nullable={column['nullable']}"
                )

            pk = inspector.get_pk_constraint(
                name, schema=settings.oracle_schema
            ).get("constrained_columns") or []
            print(f"  PRIMARY KEY: {tuple(pk) if pk else '(none)'}")

            foreign_keys = inspector.get_foreign_keys(
                name, schema=settings.oracle_schema
            )
            if not foreign_keys:
                print("  FOREIGN KEYS: (none declared)")
            else:
                for foreign_key in foreign_keys:
                    print(
                        "  FOREIGN KEY: "
                        f"{tuple(foreign_key.get('constrained_columns') or ())} "
                        "-> "
                        f"{foreign_key.get('referred_table')}."
                        f"{tuple(foreign_key.get('referred_columns') or ())}"
                    )

            unique_constraints = inspector.get_unique_constraints(
                name, schema=settings.oracle_schema
            )
            if not unique_constraints:
                print("  UNIQUE CONSTRAINTS: (none declared)")
            else:
                for constraint in unique_constraints:
                    print(
                        "  UNIQUE: "
                        f"{constraint.get('name')} "
                        f"{tuple(constraint.get('column_names') or ())}"
                    )

        print(f"\nTables inspected: {len(TABLES) - len(missing)}")
        print(f"Tables missing: {len(missing)}")
        print("No business values were selected or displayed.")
        print(
            "Metadata inspection only; this does not enable search routes, "
            "field exposure, or joins."
        )
        return 1 if missing else 0

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Consumer / CIBS metadata inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
