"""Audit every physical Oracle column against the reviewed Smart Search registry.

The audit consumes the local metadata-only JSON export and the explicit field
allowlist. It never connects to Oracle, selects business rows, or enables fields.
Unmapped columns are review work, not automatically safe or unused columns.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from app.database.oracle_lms_schema import ORACLE_ENTITIES

AUDIT_FIELDS = (
    "schema_owner",
    "table_name",
    "column_name",
    "data_type",
    "nullable",
    "logical_entities",
    "logical_fields",
    "coverage_status",
    "exposure",
    "review_action",
)


def load_catalog(payload: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    """Validate and index a metadata-only Oracle export."""
    if payload.get("business_rows_selected") is not False:
        raise ValueError("Schema export must confirm business_rows_selected=false.")
    if payload.get("schema_modified") is not False:
        raise ValueError("Schema export must confirm schema_modified=false.")
    tables = payload.get("tables")
    if not isinstance(tables, list) or not tables:
        raise ValueError("Schema export must contain a non-empty tables array.")
    catalog: dict[str, dict[str, dict[str, Any]]] = {}
    for table in tables:
        name = str(table.get("table_name") or "").strip()
        columns = table.get("columns")
        if not name or not isinstance(columns, list) or name in catalog:
            raise ValueError(f"Invalid or duplicate table entry: {name!r}")
        catalog[name] = {}
        for column in columns:
            column_name = str(column.get("column_name") or "").strip()
            if not column_name or column_name in catalog[name]:
                raise ValueError(f"Invalid or duplicate column in {name}: {column_name!r}")
            catalog[name][column_name] = column
    if payload.get("table_count") not in (None, len(catalog)):
        raise ValueError("Schema export table_count does not match its tables array.")
    count = sum(len(columns) for columns in catalog.values())
    if payload.get("column_count") not in (None, count):
        raise ValueError("Schema export column_count does not match its columns array.")
    return catalog


def build_audit_rows(
    catalog: dict[str, dict[str, dict[str, Any]]],
    entities=ORACLE_ENTITIES,
    schema_owner: str = "",
) -> list[dict[str, str]]:
    """Classify every exported physical column against the explicit registry."""
    by_physical: dict[tuple[str, str], list[tuple[str, str, Any]]] = {}
    key_columns: set[tuple[str, str]] = set()
    for entity_name, entity in entities.items():
        for key in entity.key_columns:
            key_columns.add((entity.table, key))
        for logical_name, field in entity.fields.items():
            by_physical.setdefault((entity.table, field.column), []).append(
                (entity_name, logical_name, field)
            )

    rows: list[dict[str, str]] = []
    for table_name, columns in sorted(catalog.items()):
        mapped_table_entities = sorted(
            name for name, entity in entities.items() if entity.table == table_name
        )
        for column_name, column in sorted(columns.items()):
            mappings = by_physical.get((table_name, column_name), [])
            is_key = (table_name, column_name) in key_columns
            if is_key:
                entities_text = ";".join(
                    name for name, entity in entities.items()
                    if entity.table == table_name and column_name in entity.key_columns
                )
                fields_text = ""
                status, exposure = "internal_key_only", "internal_identity"
                action = "keep internal unless separately reviewed"
            elif mappings:
                entities_text = ";".join(sorted({item[0] for item in mappings}))
                fields_text = ";".join(sorted({item[1] for item in mappings}))
                displayable = any(item[2].displayable for item in mappings)
                filterable = any(item[2].filterable for item in mappings)
                if displayable:
                    status, exposure = "mapped_allowlisted", "displayable"
                elif filterable:
                    status, exposure = "mapped_restricted_projection", "filter_only"
                else:
                    status, exposure = "mapped_not_exposed", "not_exposed"
                action = "verify semantics and permissions; no automatic change"
            elif not mapped_table_entities:
                entities_text = ""
                fields_text = ""
                status, exposure = "table_not_in_registry", "not_exposed"
                action = "classify table purpose, sensitivity, keys and relationships"
            else:
                entities_text = ";".join(mapped_table_entities)
                fields_text = ""
                status, exposure = "unmapped_column_review_required", "not_exposed"
                action = "classify as display, detail, filter, sensitive, lookup or excluded"
            rows.append({
                "schema_owner": schema_owner,
                "table_name": table_name,
                "column_name": column_name,
                "data_type": str(column.get("data_type") or ""),
                "nullable": str(column.get("nullable") or ""),
                "logical_entities": entities_text,
                "logical_fields": fields_text,
                "coverage_status": status,
                "exposure": exposure,
                "review_action": action,
            })
    return rows


def write_summary(path: Path, rows: list[dict[str, str]], table_count: int) -> None:
    counts = Counter(row["coverage_status"] for row in rows)
    table_status = Counter(
        row["table_name"] for row in rows
        if row["coverage_status"] == "table_not_in_registry"
    )
    lines = [
        "# Oracle physical-column coverage audit",
        "",
        "- Source: local Oracle dictionary metadata export and reviewed Smart Search allowlist.",
        "- No Oracle connection or business-row query is performed by this audit.",
        "- Unmapped columns are not automatically safe, unused, or approved for exposure.",
        "",
        "## Coverage totals",
        "",
        f"- Physical tables: {table_count}",
        f"- Physical columns: {len(rows)}",
        "",
        "| Classification | Columns |",
        "|---|---:|",
    ]
    lines.extend(f"| {name} | {count} |" for name, count in sorted(counts.items()))
    lines.extend([
        "",
        "## Required interpretation",
        "",
        "- `mapped_allowlisted`: explicit registry mapping exists and is displayable.",
        "- `mapped_restricted_projection`: mapped but not displayable by default; filter-only.",
        "- `internal_key_only`: identity key, not an ordinary result field.",
        "- `unmapped_column_review_required`: column on a mapped table; must be classified before claiming full coverage.",
        "- `table_not_in_registry`: table is outside the current allowlist and needs table-level classification.",
        "",
        "This audit does not prove UI semantic parity, lookup labels, relationship integrity, report formulas, or authorization.",
        "It deliberately does not auto-add any column to Smart Search.",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit every Oracle physical column against the reviewed Smart Search registry."
    )
    parser.add_argument(
        "--schema-json",
        default=".local_audit/oracle_schema/oracle_full_schema_inventory.json",
    )
    parser.add_argument("--output-dir", default=".local_audit/field_coverage")
    args = parser.parse_args()
    schema_path = Path(args.schema_json).expanduser()
    output_dir = Path(args.output_dir).expanduser()
    if not schema_path.is_file():
        print(f"ERROR: Oracle schema export not found: {schema_path}")
        print("Run uv run python -m scripts.export_oracle_full_schema_inventory first.")
        return 2
    try:
        payload = json.loads(schema_path.read_text(encoding="utf-8"))
        catalog = load_catalog(payload)
        rows = build_audit_rows(
            catalog,
            schema_owner=str(payload.get("schema_owner") or ""),
        )
    except (OSError, json.JSONDecodeError, ValueError, TypeError, KeyError) as error:
        print(f"ERROR: Invalid audit input: {type(error).__name__}: {error}")
        return 1
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "oracle_physical_column_coverage.csv"
    md_path = output_dir / "oracle_physical_column_coverage.md"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=AUDIT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    write_summary(md_path, rows, len(catalog))
    counts = Counter(row["coverage_status"] for row in rows)
    print("LESCO LMS Oracle physical-column coverage audit")
    print("Metadata only; no business rows selected; no schema changes.")
    print(f"Tables: {len(catalog)}")
    print(f"Physical columns: {len(rows)}")
    for status, count in sorted(counts.items()):
        print(f"{status}: {count}")
    print(f"CSV: {csv_path.resolve()}")
    print(f"Summary: {md_path.resolve()}")
    print("Unmapped fields remain excluded until individually reviewed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
