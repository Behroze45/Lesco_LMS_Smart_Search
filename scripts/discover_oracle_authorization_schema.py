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


def _safe_text(value: object) -> str:
    """Format unusual Oracle dialect metadata without aborting discovery."""
    try:
        return str(value)
    except Exception:  # noqa: BLE001 - tolerate dialect-specific metadata formatting errors.
        return f"<{type(value).__name__}>"


def _safe_names(values: object) -> str:
    if not values:
        return ""
    try:
        return ", ".join(_safe_text(value) for value in values)
    except Exception:  # noqa: BLE001 - tolerate unusual metadata containers.
        return f"<unrenderable {type(values).__name__}>"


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
            print(f"Inspecting schema {schema}...", flush=True)
            try:
                tables = tuple(inspector.get_table_names(schema=schema))
            except Exception as error:  # noqa: BLE001 - isolate schema-specific metadata failures.
                print(f"  TABLE LIST unavailable ({type(error).__name__})")
                continue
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
                    name for name in tables
                    if name.casefold() in (
                        BSS_SPATIE_CORE_TABLES | BSS_SPATIE_OPTIONAL_TABLES | LEGACY_LMS_TABLES
                        | ({"modules"} if classification["bss_spatie_candidate"] else set())
                    )
                ),
                key=str.casefold,
            )
            print(f"  Matching tables: {', '.join(relevant)}")
            for table_name in relevant:
                print(f"  TABLE {table_name}", flush=True)
                metadata_calls = (
                    ("COLUMNS", inspector.get_columns),
                    ("PRIMARY KEY", inspector.get_pk_constraint),
                    ("UNIQUE CONSTRAINTS", inspector.get_unique_constraints),
                    ("INDEXES", inspector.get_indexes),
                    ("FOREIGN KEYS", inspector.get_foreign_keys),
                )
                metadata = {}
                for label, load_metadata in metadata_calls:
                    try:
                        metadata[label] = load_metadata(table_name, schema=schema)
                    except Exception as error:  # noqa: BLE001 - isolate each metadata category.
                        metadata[label] = None
                        print(f"    {label}: unavailable ({type(error).__name__})")
                try:
                    for column in metadata["COLUMNS"] or ():
                        print(
                            f"    COLUMN {_safe_text(column.get('name'))} "
                            f"type={_safe_text(column.get('type'))} "
                            f"nullable={_safe_text(column.get('nullable', True))}"
                        )
                    pk_columns = (metadata["PRIMARY KEY"] or {}).get("constrained_columns") or []
                    if pk_columns:
                        print(f"    PRIMARY KEY: {_safe_names(pk_columns)}")
                    for unique in metadata["UNIQUE CONSTRAINTS"] or ():
                        cols = unique.get("column_names") or []
                        if cols:
                            print(f"    UNIQUE: {_safe_names(cols)}")
                    for index in metadata["INDEXES"] or ():
                        cols = index.get("column_names") or []
                        if cols:
                            print(
                                f"    INDEX {_safe_text(index.get('name') or '<unnamed>')}: "
                                f"{_safe_names(cols)} unique={bool(index.get('unique'))}"
                            )
                    for fk in metadata["FOREIGN KEYS"] or ():
                        source = fk.get("constrained_columns") or []
                        target = fk.get("referred_columns") or []
                        target_schema = fk.get("referred_schema") or schema
                        target_table = fk.get("referred_table") or "<unknown>"
                        if source and target:
                            print(
                                f"    FOREIGN KEY {_safe_names(source)} -> "
                                f"{_safe_text(target_schema)}.{_safe_text(target_table)}"
                                f"({_safe_names(target)})"
                            )
                except Exception as error:  # noqa: BLE001 - malformed metadata must not abort discovery.
                    print(f"    METADATA FORMAT unavailable ({type(error).__name__})")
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
        import traceback

        frames = traceback.extract_tb(error.__traceback__)
        location = frames[-1] if frames else None
        where = f" at {location.filename}:{location.lineno} ({location.name})" if location else ""
        print(
            "ERROR: Authorization schema discovery failed. "
            f"{type(error).__name__}{where}. Check the Oracle connection and metadata privileges."
        )
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
