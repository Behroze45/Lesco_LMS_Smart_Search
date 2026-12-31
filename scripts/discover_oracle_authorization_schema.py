"""Discover accessible Oracle schemas containing BSS or legacy LMS auth tables.

Metadata-only: no credentials, user rows, role assignments, or permission rows
are selected. Run against the Oracle test database using a SELECT-only account.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Direct execution sets sys.path[0] to scripts/, not the repository root.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from sqlalchemy import inspect  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from app.core.config import settings  # noqa: E402

BSS_SPATIE_CORE_TABLES = frozenset(
    {
        "users",
        "roles",
        "permissions",
        "model_has_roles",
        "role_has_permissions",
    }
)
BSS_SPATIE_OPTIONAL_TABLES = frozenset(
    {"model_has_permissions", "personal_access_tokens"}
)
LEGACY_LMS_TABLES = frozenset({"users", "designation", "menu_role", "menu"})
SYSTEM_SCHEMAS = frozenset(
    {
        "ANONYMOUS",
        "APEX_030200",
        "APEX_PUBLIC_USER",
        "AUDSYS",
        "CTXSYS",
        "DBSNMP",
        "DIP",
        "GSMADMIN_INTERNAL",
        "LBACSYS",
        "MDSYS",
        "OJVMSYS",
        "OLAPSYS",
        "ORACLE_OCM",
        "ORDDATA",
        "ORDPLUGINS",
        "ORDSYS",
        "OUTLN",
        "SYS",
        "SYSTEM",
        "WMSYS",
        "XDB",
    }
)


def classify_authorization_schema(table_names: tuple[str, ...] | list[str]) -> dict:
    """Classify schema metadata without assuming legacy tables are BSS auth."""
    normalized = {name.casefold() for name in table_names}
    bss_core = BSS_SPATIE_CORE_TABLES.issubset(normalized)
    legacy = LEGACY_LMS_TABLES.issubset(normalized)
    return {
        "bss_spatie_candidate": bss_core,
        "legacy_lms_candidate": legacy,
        "bss_missing_core_tables": sorted(BSS_SPATIE_CORE_TABLES - normalized),
        "bss_optional_tables": sorted(BSS_SPATIE_OPTIONAL_TABLES & normalized),
    }


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        enable_read_only_transactions(engine)
        inspector = inspect(engine)
        schema_names = tuple(inspector.get_schema_names())
        matches = 0
        print("Oracle authorization-schema discovery")
        print("Read-only Oracle metadata only; no user or credential rows selected.")
        print("BSS Spatie core: users, roles, permissions, model_has_roles, role_has_permissions.")
        print("Legacy LMS candidate: Users, Designation, Menu_Role, Menu.")
        for schema in sorted(schema_names, key=str.casefold):
            if schema.upper() in SYSTEM_SCHEMAS:
                continue
            tables = tuple(inspector.get_table_names(schema=schema))
            classification = classify_authorization_schema(tables)
            if not classification["bss_spatie_candidate"] and not classification[
                "legacy_lms_candidate"
            ]:
                continue
            matches += 1
            print(f"\nSCHEMA {schema}")
            print(
                "  Classification: "
                + ", ".join(
                    name
                    for name, enabled in (
                        ("BSS Spatie candidate", classification["bss_spatie_candidate"]),
                        ("legacy LMS candidate", classification["legacy_lms_candidate"]),
                    )
                    if enabled
                )
            )
            relevant = sorted(
                (
                    name
                    for name in tables
                    if name.casefold() in (
                        BSS_SPATIE_CORE_TABLES
                        | BSS_SPATIE_OPTIONAL_TABLES
                        | LEGACY_LMS_TABLES
                    )
                ),
                key=str.casefold,
            )
            print(f"  Matching tables: {', '.join(relevant)}")
            # Inspect structural metadata only. Never select credential or grant rows.
            for table_name in relevant:
                print(f"  TABLE {table_name}")
                metadata_calls = (
                    ("COLUMNS", lambda: inspector.get_columns(table_name, schema=schema)),
                    ("PRIMARY KEY", lambda: inspector.get_pk_constraint(table_name, schema=schema)),
                    ("UNIQUE CONSTRAINTS", lambda: inspector.get_unique_constraints(table_name, schema=schema)),
                    ("INDEXES", lambda: inspector.get_indexes(table_name, schema=schema)),
                    ("FOREIGN KEYS", lambda: inspector.get_foreign_keys(table_name, schema=schema)),
                )
                metadata = {}
                for label, load_metadata in metadata_calls:
                    try:
                        metadata[label] = load_metadata()
                    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
                        metadata[label] = None
                        print(f"    {label}: unavailable ({type(error).__name__})")
                for column in metadata["COLUMNS"] or ():
                    print(
                        "    COLUMN "
                        f"{column['name']} "
                        f"type={column['type']} "
                        f"nullable={column.get('nullable', True)}"
                    )
                primary_key = metadata["PRIMARY KEY"] or {}
                pk_columns = primary_key.get("constrained_columns") or []
                if pk_columns:
                    print(f"    PRIMARY KEY: {', '.join(pk_columns)}")
                for unique in metadata["UNIQUE CONSTRAINTS"] or ():
                    unique_columns = unique.get("column_names") or []
                    if unique_columns:
                        print(f"    UNIQUE: {', '.join(unique_columns)}")
                for index in metadata["INDEXES"] or ():
                    index_columns = index.get("column_names") or []
                    if index_columns:
                        print(
                            "    INDEX "
                            f"{index.get('name') or '<unnamed>'}: "
                            f"{', '.join(index_columns)} "
                            f"unique={bool(index.get('unique'))}"
                        )
                for foreign_key in metadata["FOREIGN KEYS"] or ():
                    source_columns = foreign_key.get("constrained_columns") or []
                    target_columns = foreign_key.get("referred_columns") or []
                    target_schema = foreign_key.get("referred_schema") or schema
                    target_table = foreign_key.get("referred_table") or "<unknown>"
                    if source_columns and target_columns:
                        print(
                            "    FOREIGN KEY "
                            f"{', '.join(source_columns)} -> "
                            f"{target_schema}.{target_table}"
                            f"({', '.join(target_columns)})"
                        )
            if classification["bss_missing_core_tables"]:
                print(
                    "  Missing BSS core tables: "
                    + ", ".join(classification["bss_missing_core_tables"])
                )
        print(f"\nCandidate schemas found: {matches}")
        print(
            "A BSS candidate still requires column/hash/2FA/API-contract review; "
            "this discovery does not authenticate anyone."
        )
    except (SQLAlchemyError, ValueError, TypeError) as error:
        print(
            "ERROR: Authorization schema discovery failed. "
            f"{type(error).__name__}. Check the Oracle connection and metadata privileges."
        )
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
