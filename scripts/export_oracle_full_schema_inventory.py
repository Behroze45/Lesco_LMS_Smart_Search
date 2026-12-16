"""Export a complete Oracle schema inventory using dictionary metadata only.

No application/business rows are selected. The read-only transaction guard is
enabled before any Oracle dictionary query.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def _rows(connection, statement: str, parameters: dict) -> list[dict]:
    result = connection.execute(text(statement), parameters).mappings().all()
    return [
        {str(key).lower(): value for key, value in row.items()}
        for row in result
    ]


def _group_constraints(rows: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, dict[str, dict]] = defaultdict(dict)
    for row in rows:
        table_name = str(row["table_name"])
        constraint_name = str(row["constraint_name"])
        item = grouped[table_name].setdefault(
            constraint_name,
            {
                "name": constraint_name,
                "type": row["constraint_type"],
                "status": row["status"],
                "validated": row["validated"],
                "columns": [],
                "referenced_table": row.get("referenced_table"),
                "referenced_columns": [],
            },
        )
        column = row.get("column_name")
        if column and column not in item["columns"]:
            item["columns"].append(column)
        referenced_column = row.get("referenced_column")
        if referenced_column and referenced_column not in item["referenced_columns"]:
            item["referenced_columns"].append(referenced_column)
    return {
        table: sorted(items.values(), key=lambda item: item["name"])
        for table, items in grouped.items()
    }


def _group_indexes(rows: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, dict[str, dict]] = defaultdict(dict)
    for row in rows:
        table_name = str(row["table_name"])
        index_name = str(row["index_name"])
        item = grouped[table_name].setdefault(
            index_name,
            {
                "name": index_name,
                "uniqueness": row["uniqueness"],
                "status": row["status"],
                "index_type": row["index_type"],
                "columns": [],
            },
        )
        column = row.get("column_name")
        if column:
            item["columns"].append(
                {
                    "position": row["column_position"],
                    "name": column,
                    "descending": row.get("descend"),
                }
            )
    return {
        table: sorted(items.values(), key=lambda item: item["name"])
        for table, items in grouped.items()
    }


def _markdown(owner: str, tables: list[dict]) -> str:
    lines = [
        "# Oracle full schema inventory",
        "",
        f"- Schema owner: {owner}",
        f"- Tables: {len(tables)}",
        f"- Columns: {sum(len(table['columns']) for table in tables)}",
        "- Source: Oracle data dictionary metadata only",
        "- Business rows selected: none",
        "- Schema changes: none",
        "",
        "## Table-by-table inventory",
        "",
    ]
    for table in tables:
        lines.extend(
            [
                f"### {table['table_name']}",
                "",
                f"Columns: {len(table['columns'])}",
                "",
                "| Position | Column | Oracle type | Nullable |",
                "|---:|---|---|---|",
            ]
        )
        for column in table["columns"]:
            lines.append(
                f"| {column['column_id']} | {column['column_name']} | "
                f"{column['data_type']} | {column['nullable']} |"
            )
        constraints = table["constraints"]
        if constraints:
            lines.extend(["", "Constraints:"])
            for constraint in constraints:
                columns = ", ".join(constraint["columns"]) or "(no column)"
                detail = (
                    f"- {constraint['type']} {constraint['name']}: {columns}; "
                    f"status={constraint['status']}; validated={constraint['validated']}"
                )
                if constraint.get("referenced_table"):
                    detail += (
                        f"; references {constraint['referenced_table']}("
                        f"{', '.join(constraint['referenced_columns'])})"
                    )
                lines.append(detail)
        indexes = table["indexes"]
        if indexes:
            lines.extend(["", "Indexes:"])
            for index in indexes:
                names = ", ".join(item["name"] for item in index["columns"])
                lines.append(
                    f"- {index['name']}: {index['uniqueness']}, "
                    f"{index['status']}, {index['index_type']}; columns={names}"
                )
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in your local .env.")
        return 2
    owner = (settings.oracle_schema or "").strip().upper()
    if not owner:
        print("ERROR: ORACLE_SCHEMA must identify the LMS schema owner.")
        return 2

    parser = argparse.ArgumentParser(
        description="Export Oracle table/column/key/index metadata without business rows."
    )
    parser.add_argument(
        "--output-dir",
        default=".local_audit/oracle_schema",
        help="Local output directory (default: .local_audit/oracle_schema)",
    )
    args = parser.parse_args()
    output_dir = Path(args.output_dir).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection, connection.begin():
            table_rows = _rows(
                connection,
                """
                SELECT TABLE_NAME
                FROM ALL_TABLES
                WHERE OWNER = :owner
                ORDER BY TABLE_NAME
                """,
                {"owner": owner},
            )
            column_rows = _rows(
                connection,
                """
                SELECT TABLE_NAME, COLUMN_ID, COLUMN_NAME, DATA_TYPE,
                       DATA_LENGTH, DATA_PRECISION, DATA_SCALE, NULLABLE
                FROM ALL_TAB_COLUMNS
                WHERE OWNER = :owner
                ORDER BY TABLE_NAME, COLUMN_ID
                """,
                {"owner": owner},
            )
            constraint_rows = _rows(
                connection,
                """
                SELECT c.TABLE_NAME, c.CONSTRAINT_NAME, c.CONSTRAINT_TYPE,
                       c.STATUS, c.VALIDATED, cc.COLUMN_NAME, cc.POSITION,
                       rc.TABLE_NAME AS REFERENCED_TABLE,
                       rcc.COLUMN_NAME AS REFERENCED_COLUMN
                FROM ALL_CONSTRAINTS c
                LEFT JOIN ALL_CONS_COLUMNS cc
                  ON cc.OWNER = c.OWNER
                 AND cc.CONSTRAINT_NAME = c.CONSTRAINT_NAME
                 AND cc.TABLE_NAME = c.TABLE_NAME
                LEFT JOIN ALL_CONSTRAINTS rc
                  ON rc.OWNER = c.R_OWNER
                 AND rc.CONSTRAINT_NAME = c.R_CONSTRAINT_NAME
                 AND rc.CONSTRAINT_TYPE IN ('P', 'U')
                LEFT JOIN ALL_CONS_COLUMNS rcc
                  ON rcc.OWNER = rc.OWNER
                 AND rcc.CONSTRAINT_NAME = rc.CONSTRAINT_NAME
                 AND rcc.TABLE_NAME = rc.TABLE_NAME
                 AND rcc.POSITION = cc.POSITION
                WHERE c.OWNER = :owner
                  AND c.CONSTRAINT_TYPE IN ('P', 'U', 'R')
                ORDER BY c.TABLE_NAME, c.CONSTRAINT_NAME, cc.POSITION
                """,
                {"owner": owner},
            )
            index_rows = _rows(
                connection,
                """
                SELECT i.TABLE_NAME, i.INDEX_NAME, i.UNIQUENESS, i.STATUS,
                       i.INDEX_TYPE, ic.COLUMN_NAME, ic.COLUMN_POSITION,
                       ic.DESCEND
                FROM ALL_INDEXES i
                LEFT JOIN ALL_IND_COLUMNS ic
                  ON ic.INDEX_OWNER = i.OWNER
                 AND ic.INDEX_NAME = i.INDEX_NAME
                 AND ic.TABLE_OWNER = i.TABLE_OWNER
                 AND ic.TABLE_NAME = i.TABLE_NAME
                WHERE i.TABLE_OWNER = :owner
                ORDER BY i.TABLE_NAME, i.INDEX_NAME, ic.COLUMN_POSITION
                """,
                {"owner": owner},
            )
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Oracle schema inventory failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    constraints_by_table = _group_constraints(constraint_rows)
    indexes_by_table = _group_indexes(index_rows)
    columns_by_table: dict[str, list[dict]] = defaultdict(list)
    for row in column_rows:
        columns_by_table[str(row["table_name"])].append(row)

    tables = []
    for row in table_rows:
        name = str(row["table_name"])
        tables.append(
            {
                "table_name": name,
                "columns": columns_by_table.get(name, []),
                "constraints": constraints_by_table.get(name, []),
                "indexes": indexes_by_table.get(name, []),
            }
        )

    payload = {
        "schema_owner": owner,
        "source": "Oracle ALL_TABLES / ALL_TAB_COLUMNS / ALL_CONSTRAINTS / ALL_INDEXES",
        "business_rows_selected": False,
        "schema_modified": False,
        "table_count": len(tables),
        "column_count": sum(len(table["columns"]) for table in tables),
        "tables": tables,
    }
    json_path = output_dir / "oracle_full_schema_inventory.json"
    csv_path = output_dir / "oracle_full_schema_columns.csv"
    markdown_path = output_dir / "oracle_full_schema_inventory.md"

    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "table_name", "column_id", "column_name", "data_type",
                "data_length", "data_precision", "data_scale", "nullable",
            ],
        )
        writer.writeheader()
        for table in tables:
            for column in table["columns"]:
                writer.writerow({"table_name": table["table_name"], **column})
    markdown_path.write_text(_markdown(owner, tables), encoding="utf-8")

    print("LESCO LMS Oracle full schema inventory")
    print("Dictionary metadata only; no business rows selected.")
    print("Read-only transaction guard enabled; no schema changes attempted.")
    print(f"Tables: {payload['table_count']}")
    print(f"Columns: {payload['column_count']}")
    print(f"JSON: {json_path.resolve()}")
    print(f"CSV: {csv_path.resolve()}")
    print(f"Markdown: {markdown_path.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
