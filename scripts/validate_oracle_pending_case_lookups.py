"""Validate Pending Cases organisational lookup candidates using aggregates only.

The script compares Cases.SubdivisionCode with both reviewed hierarchy objects.
It reports key uniqueness, label completeness, case coverage, and join fan-out.
No business values are selected or printed, and no schema/data writes occur.
"""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

HIERARCHY_TABLES = ("SUBDIV_HIERARCHY", "TBL_SUBDIV_HIERARCHY")
HIERARCHY_FIELDS = (
    "SUBDIV_CODE",
    "SUBDIV_NAME",
    "DIV_CODE",
    "DIV_NAME",
    "CIR_CODE",
    "CIR_NAME",
    "REG_CODE",
    "REG_NAME",
)


def _scalar(connection, statement: str, parameters: dict | None = None) -> int:
    return int(connection.execute(text(statement), parameters or {}).scalar_one() or 0)


def _quoted(schema: str, table: str) -> str:
    # Both identifiers are fixed constants; only the configured schema is dynamic.
    return f'"{schema}"."{table}"'


def _metrics(connection, schema: str, table_name: str) -> dict[str, int]:
    table = _quoted(schema, table_name)
    hierarchy_code = '"SUBDIV_CODE"'
    numeric_hierarchy_code = (
        "CASE WHEN REGEXP_LIKE(TRIM(h.\"SUBDIV_CODE\"), '^[0-9]+$') "
        'THEN TO_NUMBER(TRIM(h."SUBDIV_CODE")) END'
    )
    case_table = _quoted(schema, "Cases")
    values = {
        "rows": _scalar(connection, f"SELECT COUNT(*) FROM {table}"),
        "subdivision_code_non_null": _scalar(
            connection,
            f"SELECT COUNT({hierarchy_code}) FROM {table}",
        ),
        "subdivision_code_distinct": _scalar(
            connection,
            f"SELECT COUNT(DISTINCT {hierarchy_code}) FROM {table}",
        ),
        "subdivision_code_duplicate_groups": _scalar(
            connection,
            f"SELECT COUNT(*) FROM (SELECT {hierarchy_code} FROM {table} "
            f"WHERE {hierarchy_code} IS NOT NULL GROUP BY {hierarchy_code} "
            "HAVING COUNT(*) > 1)",
        ),
        "cases_rows": _scalar(connection, f"SELECT COUNT(*) FROM {case_table}"),
        "cases_subdivision_code_non_null": _scalar(
            connection,
            f'SELECT COUNT("SubdivisionCode") FROM {case_table}',
        ),
        "cases_matching_subdivision_code": _scalar(
            connection,
            f"SELECT COUNT(*) FROM {case_table} c WHERE c.\"SubdivisionCode\" IS NOT NULL "
            f"AND EXISTS (SELECT 1 FROM {table} h WHERE "
            f"{numeric_hierarchy_code} = c.\"SubdivisionCode\")",
        ),
        "joined_case_rows": _scalar(
            connection,
            f"SELECT COUNT(*) FROM {case_table} c JOIN {table} h ON "
            f"{numeric_hierarchy_code} = c.\"SubdivisionCode\"",
        ),
    }
    for field in HIERARCHY_FIELDS:
        values[f"{field.lower()}_non_null"] = _scalar(
            connection,
            f'SELECT COUNT("{field}") FROM {table}',
        )
    return values


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle before running this validator.")
        return 2

    schema = (settings.oracle_schema or "").strip()
    if not schema or not schema.replace("_", "").isalnum():
        print("ERROR: ORACLE_SCHEMA must be configured to a safe schema name.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection:
            results = {
                name: _metrics(connection, schema, name)
                for name in HIERARCHY_TABLES
            }
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Pending Cases hierarchy validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Pending Cases hierarchy lookup validation")
    print(f"Schema: {schema}")
    print("Aggregate counts only; no business values or rows are returned.")
    print("Both hierarchy candidates are evaluated independently.")
    for table_name, metrics in results.items():
        print(f"\n{table_name}")
        for label, value in metrics.items():
            print(f"  {label}: {value}")
        matched = metrics["cases_matching_subdivision_code"]
        joined = metrics["joined_case_rows"]
        unique = metrics["subdivision_code_duplicate_groups"] == 0
        print(f"  subdivision_code_unique: {unique}")
        print(f"  case_join_has_no_fanout: {matched == joined}")
        print(
            "  candidate_join_ready_for_review: "
            f"{unique and matched == joined}"
        )

    print(
        "\nA candidate is not approved by this script alone. Review coverage, "
        "uniqueness, name completeness, and business semantics before enabling "
        "the Case-to-hierarchy relationship."
    )
    print("Read-only transaction guard was enabled; no writes were attempted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
