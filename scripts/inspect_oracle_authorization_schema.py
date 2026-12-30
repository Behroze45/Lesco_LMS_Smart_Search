"""Inspect LMS authorization schema metadata without reading user/role rows.

This is a read-only discovery step. It does not enable authentication tables for
Smart Search, assign roles, or expose permission records as business search data.
"""

from __future__ import annotations

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

AUTHORIZATION_TABLES = (
    "ROLES",
    "ROLE_HAS_PERMISSIONS",
    "PERMISSIONS",
    "MODEL_HAS_ROLES",
    "MODEL_HAS_PERMISSIONS",
    "USERROLE",
    "USERS",
    "Users",
    "MENU_ROLE",
    "Menu_Role",
    "MENU",
    "Menu",
    "DESIGNATION",
    "Designation",
)


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle before authorization metadata inspection.")
        return 2
    if not settings.oracle_schema:
        print("ERROR: ORACLE_SCHEMA must identify the LMS schema owner.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import (
        enable_read_only_transactions,
        inspect_oracle_schema,
    )

    try:
        enable_read_only_transactions(engine)
        tables = inspect_oracle_schema(
            engine,
            schema=settings.oracle_schema,
            table_names=AUTHORIZATION_TABLES,
        )
    except (SQLAlchemyError, ValueError, TypeError) as error:
        print(
            "ERROR: Authorization metadata inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    found = {table.name: table for table in tables}
    print("LESCO LMS authorization schema inspection")
    print("Oracle dictionary metadata only; no business/user/role rows selected.")
    print("No schema changes; no authorization table enabled for Smart Search.")
    print(f"Schema owner: {settings.oracle_schema}")
    print(f"Candidate objects: {len(AUTHORIZATION_TABLES)}")
    print(f"Objects found: {len(tables)}")

    for requested in AUTHORIZATION_TABLES:
        table = found.get(requested)
        if table is None:
            print(f"\nMISSING or exact-name mismatch: {requested}")
            continue
        print(f"\nTABLE {table.name}")
        print(f"  Primary key: {', '.join(table.primary_key) or '(not declared)'}")
        for column in table.columns:
            print(f"  COLUMN {column.name}: {column.data_type}; nullable={column.nullable}")
        if table.foreign_keys:
            for _, target, local, remote in table.foreign_keys:
                print(
                    "  FOREIGN KEY "
                    f"{', '.join(local) or '?'} -> {target}.{', '.join(remote) or '?'}"
                )
        else:
            print("  Foreign keys: none declared")

    print("\nMetadata inspection complete. Review exact columns and identity model before implementation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
