"""Compare UI field-source candidates with a local Oracle metadata export.

This utility reads only the authenticated UI inventory, its mapping-candidate
CSV, and the metadata-only Oracle schema export. It never connects to Oracle,
selects business rows, or modifies the LMS/schema. A column-name match is
reported as metadata existence only, never as semantic approval.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any


OUTPUT_COLUMNS = (
    "schema_candidate_validation",
    "schema_actual_data_type",
    "schema_nullable",
)


def _load_schema_catalog(
    payload: dict[str, Any],
) -> dict[str, dict[str, dict[str, Any]]]:
    """Validate the export safety flags and index exact table/column names."""
    if payload.get("business_rows_selected") is not False:
        raise ValueError("Schema export must confirm business_rows_selected=false.")
    if payload.get("schema_modified") is not False:
        raise ValueError("Schema export must confirm schema_modified=false.")

    tables = payload.get("tables")
    if not isinstance(tables, list) or not tables:
        raise ValueError("Schema export does not contain a non-empty tables array.")

    catalog: dict[str, dict[str, dict[str, Any]]] = {}
    for table in tables:
        if not isinstance(table, dict):
            raise TypeError("Schema export contains a malformed table entry.")
        table_name = str(table.get("table_name") or "").strip()
        columns = table.get("columns")
        if not table_name or not isinstance(columns, list):
            raise ValueError(
                "Schema export contains a table without a name/columns array."
            )
        if table_name in catalog:
            raise ValueError(f"Duplicate table name in schema export: {table_name}")

        column_map: dict[str, dict[str, Any]] = {}
        for column in columns:
            if not isinstance(column, dict):
                raise TypeError(f"Malformed column entry in table {table_name}.")
            column_name = str(column.get("column_name") or "").strip()
            if not column_name:
                raise ValueError(f"Unnamed column found in table {table_name}.")
            if column_name in column_map:
                raise ValueError(
                    f"Duplicate column in schema export: {table_name}.{column_name}"
                )
            column_map[column_name] = column
        catalog[table_name] = column_map

    computed_table_count = len(catalog)
    computed_column_count = sum(len(columns) for columns in catalog.values())
    declared_table_count = payload.get("table_count")
    declared_column_count = payload.get("column_count")
    if (
        declared_table_count is not None
        and int(declared_table_count) != computed_table_count
    ):
        raise ValueError("Schema export table_count does not match its tables array.")
    if (
        declared_column_count is not None
        and int(declared_column_count) != computed_column_count
    ):
        raise ValueError("Schema export column_count does not match its columns array.")
    return catalog


def _reconcile_mapping_rows(
    rows: list[dict[str, str]],
    catalog: dict[str, dict[str, dict[str, Any]]],
) -> list[dict[str, str]]:
    """Add physical metadata existence checks without approving semantic mappings."""
    output: list[dict[str, str]] = []
    for source_row in rows:
        row = dict(source_row)
        table_name = (row.get("oracle_table_candidate") or "").strip()
        column_name = (row.get("oracle_column_candidate") or "").strip()
        row.update({key: "" for key in OUTPUT_COLUMNS})

        if not table_name and not column_name:
            row["schema_candidate_validation"] = "no_physical_candidate_supplied"
        elif not table_name or not column_name:
            row["schema_candidate_validation"] = (
                "incomplete_table_or_column_candidate"
            )
        elif table_name not in catalog:
            row["schema_candidate_validation"] = "table_not_found_exact_case"
        elif column_name not in catalog[table_name]:
            row["schema_candidate_validation"] = "column_not_found_exact_case"
        else:
            column = catalog[table_name][column_name]
            row["schema_candidate_validation"] = (
                "column_exists_metadata_only_semantics_not_approved"
            )
            row["schema_actual_data_type"] = str(column.get("data_type") or "")
            row["schema_nullable"] = str(column.get("nullable") or "")
        output.append(row)
    return output


def _unreferenced_columns(
    catalog: dict[str, dict[str, dict[str, Any]]],
    rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    """List columns not named by any current UI mapping candidate row."""
    candidates = {
        (
            (row.get("oracle_table_candidate") or "").strip(),
            (row.get("oracle_column_candidate") or "").strip(),
        )
        for row in rows
    }
    candidates.discard(("", ""))

    output = []
    for table_name, columns in sorted(catalog.items()):
        for column_name, column in sorted(columns.items()):
            if (table_name, column_name) in candidates:
                continue
            output.append(
                {
                    "table_name": table_name,
                    "column_name": column_name,
                    "data_type": str(column.get("data_type") or ""),
                    "nullable": str(column.get("nullable") or ""),
                    "review_status": "not_referenced_by_current_ui_candidate_map",
                }
            )
    return output


def _write_summary(
    path: Path,
    schema_payload: dict[str, Any],
    mapping_rows: list[dict[str, str]],
    reconciled_rows: list[dict[str, str]],
    unreferenced_rows: list[dict[str, str]],
) -> None:
    route_count = len(
        {row.get("route", "") for row in mapping_rows if row.get("route")}
    )
    validations = Counter(
        row.get("schema_candidate_validation", "") for row in reconciled_rows
    )
    oracle_column_count = sum(
        len(table.get("columns", [])) for table in schema_payload.get("tables", [])
    )
    candidate_pairs = {
        (
            (row.get("oracle_table_candidate") or "").strip(),
            (row.get("oracle_column_candidate") or "").strip(),
        )
        for row in mapping_rows
        if (row.get("oracle_table_candidate") or "").strip()
        and (row.get("oracle_column_candidate") or "").strip()
    }
    lines = [
        "# LMS UI / Oracle schema metadata reconciliation",
        "",
        "- This report checks candidate table/column existence only.",
        (
            "- It does not approve field semantics, sensitivity, joins, report logic, "
            "or Smart Search exposure."
        ),
        "- No Oracle connection or business-row query is performed by this utility.",
        "",
        "## Inventory totals",
        "",
        f"- Schema owner: {schema_payload.get('schema_owner', '(not recorded)')}",
        f"- Oracle tables: {len(schema_payload.get('tables', []))}",
        f"- Oracle columns: {oracle_column_count}",
        f"- UI mapping rows: {len(mapping_rows)}",
        f"- UI routes represented in mapping CSV: {route_count}",
        f"- Distinct table/column candidate pairs: {len(candidate_pairs)}",
        (
            "- Oracle columns not referenced by current candidate map: "
            f"{len(unreferenced_rows)}"
        ),
        "",
        "## Candidate validation results",
        "",
        "| Result | Rows |",
        "|---|---:|",
    ]
    for label, count in sorted(validations.items()):
        lines.append(f"| {label} | {count} |")
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            (
                "A result of column_exists_metadata_only_semantics_not_approved "
                "means only that the exact-case Oracle table and column occur in the "
                "supplied dictionary export. It is not proof that the UI field uses "
                "that column. Business meaning, lookup labels, sensitive-data policy, "
                "relationship integrity, and report parity remain separate gates."
            ),
            "",
            (
                "Rows in oracle_columns_not_referenced_by_ui_candidates.csv are "
                "not proven unused. They are simply absent from the current first-pass "
                "candidate set and need classification against the full module/report "
                "inventory."
            ),
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("Mapping CSV has no header row.")
        return list(reader.fieldnames), list(reader)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Validate LMS UI mapping candidates against an Oracle metadata JSON "
            "export."
        )
    )
    parser.add_argument(
        "--mapping-csv",
        default=".local_audit/lms_ui_oracle_reconciliation_full.csv",
        help="UI field mapping candidate CSV (local audit artifact)",
    )
    parser.add_argument(
        "--schema-json",
        default=".local_audit/oracle_schema/oracle_full_schema_inventory.json",
        help="Metadata-only Oracle schema JSON exported by the LMS inventory script",
    )
    parser.add_argument(
        "--output-dir",
        default=".local_audit/reconciliation",
        help="Directory for local reconciliation outputs",
    )
    args = parser.parse_args()

    mapping_path = Path(args.mapping_csv).expanduser()
    schema_path = Path(args.schema_json).expanduser()
    output_dir = Path(args.output_dir).expanduser()
    if not mapping_path.is_file():
        print(f"ERROR: Mapping CSV not found: {mapping_path}")
        return 2
    if not schema_path.is_file():
        print(f"ERROR: Oracle schema JSON not found: {schema_path}")
        print("Run scripts.export_oracle_full_schema_inventory first.")
        return 2

    try:
        mapping_fields, mapping_rows = _read_csv(mapping_path)
        schema_payload = json.loads(schema_path.read_text(encoding="utf-8"))
        if not isinstance(schema_payload, dict):
            raise TypeError("Oracle schema JSON root must be an object.")
        catalog = _load_schema_catalog(schema_payload)
        reconciled_rows = _reconcile_mapping_rows(mapping_rows, catalog)
        unreferenced_rows = _unreferenced_columns(catalog, mapping_rows)
    except (OSError, json.JSONDecodeError, csv.Error, ValueError, TypeError) as error:
        print(
            "ERROR: Reconciliation input is invalid: "
            f"{type(error).__name__}: {error}"
        )
        return 1

    output_dir.mkdir(parents=True, exist_ok=True)
    enriched_fields = list(mapping_fields) + [
        column for column in OUTPUT_COLUMNS if column not in mapping_fields
    ]
    mapping_output = output_dir / "lms_ui_oracle_schema_validation.csv"
    unused_output = output_dir / "oracle_columns_not_referenced_by_ui_candidates.csv"
    summary_output = output_dir / "lms_ui_oracle_schema_validation.md"

    with mapping_output.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=enriched_fields)
        writer.writeheader()
        writer.writerows(reconciled_rows)

    unused_fields = (
        "table_name", "column_name", "data_type", "nullable", "review_status"
    )
    with unused_output.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=unused_fields)
        writer.writeheader()
        writer.writerows(unreferenced_rows)

    _write_summary(
        summary_output,
        schema_payload,
        mapping_rows,
        reconciled_rows,
        unreferenced_rows,
    )

    validations = Counter(
        row["schema_candidate_validation"] for row in reconciled_rows
    )
    print("LMS UI / Oracle schema metadata reconciliation")
    print("Metadata only; no Oracle connection or business-row query executed.")
    print(f"Oracle tables: {len(catalog)}")
    print(f"Oracle columns: {sum(len(columns) for columns in catalog.values())}")
    print(f"UI mapping rows: {len(mapping_rows)}")
    candidate_pairs = {
        (
            row.get("oracle_table_candidate", "").strip(),
            row.get("oracle_column_candidate", "").strip(),
        )
        for row in mapping_rows
        if row.get("oracle_table_candidate", "").strip()
        and row.get("oracle_column_candidate", "").strip()
    }
    print(f"Distinct table/column candidates: {len(candidate_pairs)}")
    for label, count in sorted(validations.items()):
        print(f"{label}: {count}")
    print(f"UI mapping validation: {mapping_output.resolve()}")
    print(f"Unreferenced Oracle columns: {unused_output.resolve()}")
    print(f"Summary: {summary_output.resolve()}")
    print("No field, lookup, relationship, or report is approved by this check alone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
