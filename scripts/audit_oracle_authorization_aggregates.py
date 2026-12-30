"""Profile LMS designation/menu authorization metadata without exposing user records.

All queries are aggregate-only and read-only. No usernames, passwords, contact
details, or individual user rows are selected. This script does not approve
authorization joins or enable these tables for Smart Search.
"""

from __future__ import annotations

import re

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

TABLES = ("Users", "Designation", "Menu_Role", "Menu")


def _identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_$#]*", value):
        raise ValueError("Unsafe Oracle schema identifier.")
    return f'"{value}"'


def _print_rows(connection, heading: str, statement: str) -> None:
    print(f"\n{heading}")
    result = connection.execute(text(statement))
    rows = result.mappings().all()
    if not rows:
        print("  (no rows)")
        return
    for row in rows:
        print("  " + " | ".join(f"{key}={value}" for key, value in row.items()))


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle.")
        return 2
    if not settings.oracle_schema:
        print("ERROR: ORACLE_SCHEMA must identify the LMS schema owner.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        owner = _identifier(settings.oracle_schema)
        enable_read_only_transactions(engine)
        with engine.connect() as connection:
            print("LESCO LMS authorization aggregate audit")
            print("Read-only aggregate metadata/data profiling; no individual user rows.")
            print("No schema changes; no tables enabled for Smart Search.")
            print(f"Schema owner: {settings.oracle_schema}")
            for table in TABLES:
                _print_rows(
                    connection,
                    f"{table}: total rows",
                    f'SELECT COUNT(*) AS row_count FROM {owner}."{table}"',
                )

            _print_rows(
                connection,
                "Designation keys: total, non-null, distinct, duplicate excess",
                f"""
                SELECT COUNT(*) AS row_count,
                       COUNT("DesignationId") AS nonnull_ids,
                       COUNT(DISTINCT "DesignationId") AS distinct_ids,
                       COUNT("DesignationId") - COUNT(DISTINCT "DesignationId") AS duplicate_excess
                FROM {owner}."Designation"
                """,
            )
            _print_rows(
                connection,
                "Designation catalogue (non-sensitive designation metadata)",
                f"""
                SELECT "DesignationId", "DesignationName", "UserType", "OfficeId"
                FROM {owner}."Designation"
                ORDER BY "DesignationId"
                """,
            )
            _print_rows(
                connection,
                "Users.DesignationId aggregate linkage (no user identity)",
                f"""
                SELECT COUNT(*) AS users_total,
                       COUNT("DesignationId") AS users_with_designation,
                       COUNT(DISTINCT "DesignationId") AS distinct_designations,
                       SUM(CASE WHEN "DesignationId" IS NOT NULL
                                 AND NOT EXISTS (
                                     SELECT 1 FROM {owner}."Designation" d
                                     WHERE d."DesignationId" = u."DesignationId"
                                 )
                                THEN 1 ELSE 0 END) AS orphan_designation_refs
                FROM {owner}."Users" u
                """,
            )
            _print_rows(
                connection,
                "Menu keys: total, non-null, distinct, duplicate excess",
                f"""
                SELECT COUNT(*) AS row_count,
                       COUNT("MenuId") AS nonnull_ids,
                       COUNT(DISTINCT "MenuId") AS distinct_ids,
                       COUNT("MenuId") - COUNT(DISTINCT "MenuId") AS duplicate_excess
                FROM {owner}."Menu"
                """,
            )
            _print_rows(
                connection,
                "Menu_Role aggregate linkage and access values",
                f"""
                SELECT mr."DesignationId", mr."MenuId", m."MenuName", m."PageUrl",
                       mr."IsAccess", COUNT(*) AS mapping_rows
                FROM {owner}."Menu_Role" mr
                LEFT JOIN {owner}."Menu" m ON m."MenuId" = mr."MenuId"
                GROUP BY mr."DesignationId", mr."MenuId", m."MenuName",
                         m."PageUrl", mr."IsAccess"
                ORDER BY mr."DesignationId", mr."MenuId", mr."IsAccess"
                """,
            )
            _print_rows(
                connection,
                "Menu_Role orphan and duplicate-key profile",
                f"""
                SELECT COUNT(*) AS mapping_rows,
                       SUM(CASE WHEN mr."DesignationId" IS NOT NULL AND d."DesignationId" IS NULL
                                THEN 1 ELSE 0 END) AS orphan_designation_refs,
                       SUM(CASE WHEN mr."MenuId" IS NOT NULL AND m."MenuId" IS NULL
                                THEN 1 ELSE 0 END) AS orphan_menu_refs
                FROM {owner}."Menu_Role" mr
                LEFT JOIN {owner}."Designation" d
                       ON d."DesignationId" = mr."DesignationId"
                LEFT JOIN {owner}."Menu" m ON m."MenuId" = mr."MenuId"
                """,
            )
            _print_rows(
                connection,
                "Users.UserRoleId profile (numeric values and counts only; no user linkage)",
                f"""
                SELECT "UserRoleId", COUNT(*) AS users_count
                FROM {owner}."Users"
                WHERE "UserRoleId" IS NOT NULL
                GROUP BY "UserRoleId"
                ORDER BY "UserRoleId"
                """,
            )
        print("\nAuthorization aggregate audit complete.")
        print("These aggregates do not prove route enforcement or full-record privileges.")
    except (SQLAlchemyError, ValueError, TypeError) as error:
        print(f"ERROR: {type(error).__name__}: {error}")
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
