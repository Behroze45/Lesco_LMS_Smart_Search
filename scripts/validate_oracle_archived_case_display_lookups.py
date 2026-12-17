"""Validate Archived Cases display-value lookup candidates using aggregates only.

This script is read-only. It prints counts and numeric CaseType codes only; it
never selects or prints case, user, party-office, or court business values.
"""

import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import settings

# All identifiers are fixed manifest values, never user input.
LOOKUP_CANDIDATES = (
    (
        "Category from Cases.CaseStatusId",
        "Cases",
        "CaseStatusId",
        "CaseStatus",
        "CaseStatusId",
        "CaseStatusName",
    ),
    (
        "Case Status from latest CaseProceeding.CaseStatusId",
        "CaseProceeding",
        "CaseStatusId",
        "CaseStatus",
        "CaseStatusId",
        "CaseStatusName",
    ),
    (
        "Party Office name",
        "Cases",
        "PartyOfficeId",
        "PARTYOFFICES",
        "PARTYOFFICEID",
        "PARTYOFFICENAME",
    ),
    (
        "Entered By username",
        "Cases",
        "AddedBy",
        "Users",
        "UserId",
        "UserName",
    ),
    (
        "Entered By name (alternate USERS table)",
        "Cases",
        "AddedBy",
        "USERS",
        "ID",
        "NAME",
    ),
)


def _quoted(schema: str, table: str) -> str:
    return f'"{schema}"."{table}"'


def _scalar(connection, statement: str) -> int:
    return int(connection.execute(text(statement)).scalar_one() or 0)


def _lookup_metrics(
    connection,
    schema: str,
    source_table: str,
    source_column: str,
    lookup_table: str,
    lookup_key: str,
    label_column: str,
) -> dict[str, int]:
    source = _quoted(schema, source_table)
    lookup = _quoted(schema, lookup_table)
    source_ref = f's."{source_column}"'
    lookup_ref = f'l."{lookup_key}"'
    join = f"{source_ref} = {lookup_ref}"
    return {
        "source_rows": _scalar(connection, f"SELECT COUNT(*) FROM {source}"),
        "non_null_source_refs": _scalar(
            connection,
            f'SELECT COUNT("{source_column}") FROM {source}',
        ),
        "lookup_rows": _scalar(connection, f"SELECT COUNT(*) FROM {lookup}"),
        "lookup_key_non_null": _scalar(
            connection, f'SELECT COUNT("{lookup_key}") FROM {lookup}'
        ),
        "lookup_key_distinct": _scalar(
            connection, f'SELECT COUNT(DISTINCT "{lookup_key}") FROM {lookup}'
        ),
        "lookup_key_duplicate_groups": _scalar(
            connection,
            f'SELECT COUNT(*) FROM (SELECT "{lookup_key}" FROM {lookup} '
            f'WHERE "{lookup_key}" IS NOT NULL GROUP BY "{lookup_key}" '
            "HAVING COUNT(*) > 1)",
        ),
        "matched_source_refs": _scalar(
            connection,
            f"SELECT COUNT(*) FROM {source} s WHERE {source_ref} IS NOT NULL "
            f'AND EXISTS (SELECT 1 FROM {lookup} l WHERE {join})',
        ),
        "unmatched_source_refs": _scalar(
            connection,
            f"SELECT COUNT(*) FROM {source} s WHERE {source_ref} IS NOT NULL "
            f'AND NOT EXISTS (SELECT 1 FROM {lookup} l WHERE {join})',
        ),
        "joined_rows": _scalar(
            connection,
            f"SELECT COUNT(*) FROM {source} s JOIN {lookup} l ON {join}",
        ),
        "joined_rows_without_label": _scalar(
            connection,
            f'SELECT COUNT(*) FROM {source} s JOIN {lookup} l ON {join} '
            f'WHERE l."{label_column}" IS NULL',
        ),
    }


def _case_type_codes(connection, schema: str) -> list[str]:
    cases = _quoted(schema, "Cases")
    result = connection.execute(
        text(
            f'SELECT DISTINCT TO_CHAR("CaseType") FROM {cases} '
            'WHERE "CaseType" IS NOT NULL ORDER BY 1'
        )
    )
    return [str(row[0]) for row in result.fetchall()]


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
                label: _lookup_metrics(
                    connection,
                    schema,
                    source_table,
                    source_column,
                    lookup_table,
                    lookup_key,
                    label_column,
                )
                for (
                    label,
                    source_table,
                    source_column,
                    lookup_table,
                    lookup_key,
                    label_column,
                ) in LOOKUP_CANDIDATES
            }
            case_type_codes = _case_type_codes(connection, schema)
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Archived Cases display lookup validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Archived Cases display lookup validation")
    print(f"Schema: {schema}")
    print("Aggregate counts only; no business values or user details are returned.")
    for label, metrics in results.items():
        print(f"\n{label}")
        for name, value in metrics.items():
            print(f"  {name}: {value}")
        unique = metrics["lookup_key_duplicate_groups"] == 0
        no_fanout = metrics["matched_source_refs"] == metrics["joined_rows"]
        complete = metrics["joined_rows_without_label"] == 0
        print(f"  lookup_key_unique: {unique}")
        print(f"  join_has_no_fanout: {no_fanout}")
        print(f"  matched_labels_complete: {complete}")

    print("\nCASE TYPE")
    print(f"  distinct_numeric_codes: {len(case_type_codes)}")
    print(f"  codes: {', '.join(case_type_codes) if case_type_codes else '(none)'}")
    print(
        "\nEnable a display relationship only when the lookup key is unique, "
        "the join has no fan-out, coverage is understood, and the code-to-label "
        "semantics match the original LMS UI."
    )
    print("Read-only transaction guard was enabled; no writes were attempted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
