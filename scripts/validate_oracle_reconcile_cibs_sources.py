"""Read-only, aggregate-only validation of Reconcile Cases CIBS source candidates."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import settings

SOURCE_TABLES = (
    "TBL_CIBS_DEFERMENTS",
    "TBL_CIBS_DEFER_WITHDRAWALS",
    "TBL_CIBS_USERS",
    "TBL_CUSTOMERS",
)
FIELD_PROFILES = {
    "TBL_CIBS_DEFERMENTS": (
        "doc_id", "cust_id", "case_no", "case_id_no", "deferred_amount",
        "released_amount", "deferral_date", "last_release_date", "ro_user_id",
        "ou_id", "order_details",
    ),
    "TBL_CIBS_DEFER_WITHDRAWALS": (
        "doc_id", "parent_doc_id", "cust_id", "withdrawal_amount",
        "balance_amount", "withdrawal_date", "user_id", "order_details",
    ),
    "TBL_CIBS_USERS": ("user_id", "login", "name"),
    "TBL_CUSTOMERS": (
        "customerid", "customername", "referenceno", "cirname", "divname",
        "subdivname",
    ),
}
SUM_FIELDS = {
    ("TBL_CIBS_DEFERMENTS", "deferred_amount"),
    ("TBL_CIBS_DEFERMENTS", "released_amount"),
    ("TBL_CIBS_DEFER_WITHDRAWALS", "withdrawal_amount"),
    ("TBL_CIBS_DEFER_WITHDRAWALS", "balance_amount"),
}
DATE_FIELDS = {
    ("TBL_CIBS_DEFERMENTS", "deferral_date"),
    ("TBL_CIBS_DEFERMENTS", "last_release_date"),
    ("TBL_CIBS_DEFER_WITHDRAWALS", "withdrawal_date"),
}


def _quote(identifier: str) -> str:
    if not identifier or '"' in identifier:
        raise ValueError("Unsafe Oracle identifier.")
    return f'"{identifier}"'


def _table(schema: str, name: str) -> str:
    return f"{_quote(schema)}.{_quote(name)}"


def _scalar(connection: Any, sql: str) -> int:
    return int(connection.execute(text(sql)).scalar_one() or 0)


def _kind(data_type: str) -> str:
    value = data_type.upper()
    if "CHAR" in value or "CLOB" in value:
        return "text"
    if any(part in value for part in ("NUMBER", "FLOAT", "INTEGER", "DECIMAL")):
        return "numeric"
    if "DATE" in value or "TIMESTAMP" in value:
        return "date"
    return "other"


def _join_sql(source_column, target_column) -> str:
    source = f's."{source_column.name}"'
    target = f't."{target_column.name}"'
    left_kind = _kind(source_column.data_type)
    right_kind = _kind(target_column.data_type)
    if left_kind == right_kind == "numeric":
        return f"{source} = {target}"
    if left_kind == right_kind == "text":
        return f"TRIM({source}) = TRIM({target})"
    return f"TRIM(TO_CHAR({source})) = TRIM(TO_CHAR({target}))"


def _relationship_metrics(
    connection: Any, schema: str, source_table: str, source_column,
    target_table: str, target_column,
) -> dict[str, int]:
    source = _table(schema, source_table)
    target = _table(schema, target_table)
    source_ref = _quote(source_column.name)
    target_ref = _quote(target_column.name)
    join = _join_sql(source_column, target_column)
    return {
        "source_rows": _scalar(connection, f"SELECT COUNT(*) FROM {source}"),
        "source_non_null": _scalar(
            connection, f"SELECT COUNT({source_ref}) FROM {source}"
        ),
        "source_distinct_keys": _scalar(
            connection, f"SELECT COUNT(DISTINCT {source_ref}) FROM {source}"
        ),
        "target_rows": _scalar(connection, f"SELECT COUNT(*) FROM {target}"),
        "target_non_null": _scalar(
            connection, f"SELECT COUNT({target_ref}) FROM {target}"
        ),
        "target_distinct_keys": _scalar(
            connection, f"SELECT COUNT(DISTINCT {target_ref}) FROM {target}"
        ),
        "target_duplicate_groups": _scalar(
            connection,
            f"SELECT COUNT(*) FROM (SELECT {target_ref} FROM {target} "
            f"WHERE {target_ref} IS NOT NULL GROUP BY {target_ref} "
            "HAVING COUNT(*) > 1)",
        ),
        "matched_source_rows": _scalar(
            connection,
            f"SELECT COUNT(*) FROM {source} s WHERE s.{source_ref} IS NOT NULL "
            f"AND EXISTS (SELECT 1 FROM {target} t WHERE {join})",
        ),
        "unmatched_source_rows": _scalar(
            connection,
            f"SELECT COUNT(*) FROM {source} s WHERE s.{source_ref} IS NOT NULL "
            f"AND NOT EXISTS (SELECT 1 FROM {target} t WHERE {join})",
        ),
        "joined_rows": _scalar(
            connection, f"SELECT COUNT(*) FROM {source} s JOIN {target} t ON {join}"
        ),
    }


def _field_metrics(connection: Any, schema: str, table_name: str, column) -> dict:
    table = _table(schema, table_name)
    column_ref = _quote(column.name)
    result = {
        "non_null": _scalar(connection, f"SELECT COUNT({column_ref}) FROM {table}"),
        "distinct_non_null": _scalar(
            connection, f"SELECT COUNT(DISTINCT {column_ref}) FROM {table}"
        ),
    }
    key = (table_name.upper(), column.name.casefold())
    if key in SUM_FIELDS:
        result["sum"] = connection.execute(
            text(f"SELECT SUM({column_ref}) FROM {table}")
        ).scalar_one()
    if key in DATE_FIELDS:
        dates = connection.execute(text(
            f"SELECT TO_CHAR(MIN({column_ref}), 'YYYY-MM-DD HH24:MI:SS'), "
            f"TO_CHAR(MAX({column_ref}), 'YYYY-MM-DD HH24:MI:SS') FROM {table}"
        )).one()
        result["min"] = dates[0]
        result["max"] = dates[1]
    return result


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle before running this validator.")
        return 2
    schema = (settings.oracle_schema or "").strip()
    if not schema or not schema.replace("_", "").isalnum():
        print("ERROR: ORACLE_SCHEMA must be configured to a safe schema name.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import (
        enable_read_only_transactions,
        inspect_oracle_schema,
    )

    try:
        enable_read_only_transactions(engine)
        all_metadata = inspect_oracle_schema(engine, schema=schema)
        available = {item.name for item in all_metadata}
        by_folded_name = {name.casefold(): name for name in available}
        tables = {
            logical: by_folded_name.get(logical.casefold())
            for logical in SOURCE_TABLES
        }
        case_tables = sorted(name for name in available if name.casefold() == "cases")
        selected = tuple(
            dict.fromkeys([name for name in tables.values() if name] + case_tables)
        )
        metadata = inspect_oracle_schema(
            engine, schema=schema, table_names=selected
        )
        columns = {
            item.name: {column.name.casefold(): column for column in item.columns}
            for item in metadata
        }
        table_metadata = {item.name: item for item in metadata}

        with engine.connect() as connection:
            print("LESCO LMS Reconcile Cases / CIBS source audit")
            print(f"Schema: {schema}")
            print("Read-only; aggregate counts only; no customer/case/order/user values printed.")

            print("\nTABLES, KEYS AND RELEVANT COLUMNS")
            for logical, actual in tables.items():
                print(f"\n{logical}: {actual or 'NOT FOUND'}")
                if not actual:
                    continue
                info = table_metadata[actual]
                print(f"  rows: {_scalar(connection, f'SELECT COUNT(*) FROM {_table(schema, actual)}')}")
                print(f"  primary_key: {', '.join(info.primary_key) or '(none)'}")
                for name in FIELD_PROFILES[logical]:
                    column = columns[actual].get(name.casefold())
                    if column is not None:
                        print(f"  {column.name}: {column.data_type}")
            for actual in case_tables:
                info = table_metadata[actual]
                print(f"\n{actual}: rows={_scalar(connection, f'SELECT COUNT(*) FROM {_table(schema, actual)}')}")
                print(f"  primary_key: {', '.join(info.primary_key) or '(none)'}")
                for name in ("CaseId", "CaseNo", "ReferenceNo", "SubdivisionCode"):
                    column = columns[actual].get(name.casefold())
                    if column is not None:
                        print(f"  {column.name}: {column.data_type}")

            candidates = [
                ("deferments.customer", "TBL_CIBS_DEFERMENTS", "cust_id", "TBL_CUSTOMERS", "customerid"),
                ("withdrawals.customer", "TBL_CIBS_DEFER_WITHDRAWALS", "cust_id", "TBL_CUSTOMERS", "customerid"),
                ("deferments.RO user", "TBL_CIBS_DEFERMENTS", "ro_user_id", "TBL_CIBS_USERS", "user_id"),
                ("deferments.OU user (previously unmatched)", "TBL_CIBS_DEFERMENTS", "ou_id", "TBL_CIBS_USERS", "user_id"),
                ("withdrawals.user", "TBL_CIBS_DEFER_WITHDRAWALS", "user_id", "TBL_CIBS_USERS", "user_id"),
                ("withdrawals.parent deferment", "TBL_CIBS_DEFER_WITHDRAWALS", "parent_doc_id", "TBL_CIBS_DEFERMENTS", "doc_id"),
            ]
            for case_table in case_tables:
                candidates.extend([
                    (f"deferments.case_no -> {case_table}.CaseNo",
                     "TBL_CIBS_DEFERMENTS", "case_no", case_table, "CaseNo"),
                    (f"deferments.case_id_no -> {case_table}.CaseId",
                     "TBL_CIBS_DEFERMENTS", "case_id_no", case_table, "CaseId"),
                    (f"{case_table}.ReferenceNo -> TBL_CUSTOMERS.ReferenceNo",
                     case_table, "ReferenceNo", "TBL_CUSTOMERS", "referenceno"),
                ])

            print("\nCANDIDATE RELATIONSHIPS")
            for label, source_name, source_field, target_name, target_field in candidates:
                source_table = tables.get(source_name, source_name)
                target_table = tables.get(target_name, target_name)
                if not source_table or not target_table:
                    print(f"\n{label}: SKIPPED (table not found)")
                    continue
                source_column = columns.get(source_table, {}).get(source_field.casefold())
                target_column = columns.get(target_table, {}).get(target_field.casefold())
                if source_column is None or target_column is None:
                    print(f"\n{label}: SKIPPED (candidate column not found)")
                    continue
                metrics = _relationship_metrics(
                    connection, schema, source_table, source_column,
                    target_table, target_column,
                )
                print(f"\n{label}")
                for name, value in metrics.items():
                    print(f"  {name}: {value}")
                print(
                    "  no_fanout_for_matched_source_rows: "
                    f"{metrics['matched_source_rows'] == metrics['joined_rows']}"
                )

            print("\nFIELD NULL / DISTINCT / AMOUNT / DATE PROFILE")
            for logical, actual in tables.items():
                if not actual:
                    continue
                for name in FIELD_PROFILES[logical]:
                    column = columns[actual].get(name.casefold())
                    if column is None:
                        continue
                    metrics = _field_metrics(connection, schema, actual, column)
                    print(f"\n{actual}.{column.name}")
                    for metric, value in metrics.items():
                        print(f"  {metric}: {value}")

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Reconcile CIBS source audit failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("\nAudit complete. Candidate matches do not approve report semantics by themselves.")
    print("Read-only transaction guard was enabled; no writes were attempted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
