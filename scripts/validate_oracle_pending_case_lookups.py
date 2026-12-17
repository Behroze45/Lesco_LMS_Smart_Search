"""Validate Pending Cases organisational lookup candidates using aggregates only.

Compares Cases.SubdivisionCode with both reviewed hierarchy objects and
checks possible Court-name keys. No business values are selected or printed.
No schema or data writes are performed.
"""

import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import settings

HIERARCHY_TABLES = ("SUBDIV_HIERARCHY", "TBL_SUBDIV_HIERARCHY")
HIERARCHY_FIELDS = (
    "SUBDIV_CODE", "SUBDIV_NAME", "DIV_CODE", "DIV_NAME",
    "CIR_CODE", "CIR_NAME", "REG_CODE", "REG_NAME",
)


def _scalar(connection, statement: str) -> int:
    return int(connection.execute(text(statement)).scalar_one() or 0)


def _quoted(schema: str, table: str) -> str:
    return f'"{schema}"."{table}"'


def _hierarchy_metrics(connection, schema: str, table_name: str) -> dict[str, int]:
    table = _quoted(schema, table_name)
    cases = _quoted(schema, "Cases")
    code = '"SUBDIV_CODE"'
    numeric_code = (
        "CASE WHEN REGEXP_LIKE(TRIM(h.\"SUBDIV_CODE\"), '^[0-9]+$') "
        'THEN TO_NUMBER(TRIM(h."SUBDIV_CODE")) END'
    )
    metrics = {
        "rows": _scalar(connection, f"SELECT COUNT(*) FROM {table}"),
        "subdivision_code_non_null": _scalar(
            connection, f"SELECT COUNT({code}) FROM {table}"
        ),
"subdivision_code_non_numeric": _scalar(
            connection,
            f"SELECT COUNT(*) FROM {table} WHERE {code} IS NOT NULL "
            f"AND NOT REGEXP_LIKE(TRIM({code}), '^[0-9]+        "subdivision_code_distinct": _scalar(
            connection, f"SELECT COUNT(DISTINCT {code}) FROM {table}"
        ),
        "subdivision_code_duplicate_groups": _scalar(
            connection,
            f"SELECT COUNT(*) FROM (SELECT {code} FROM {table} "
            f"WHERE {code} IS NOT NULL GROUP BY {code} HAVING COUNT(*) > 1)",
        ),
        "cases_rows": _scalar(connection, f"SELECT COUNT(*) FROM {cases}"),
        "cases_subdivision_code_non_null": _scalar(
            connection, f'SELECT COUNT("SubdivisionCode") FROM {cases}'
        ),
        "cases_matching_subdivision_code": _scalar(
            connection,
            f'SELECT COUNT(*) FROM {cases} c WHERE c."SubdivisionCode" IS NOT NULL '
            f"AND EXISTS (SELECT 1 FROM {table} h WHERE "
            f'{numeric_code} = c."SubdivisionCode")',
        ),
        "joined_case_rows": _scalar(
            connection,
            f"SELECT COUNT(*) FROM {cases} c JOIN {table} h ON "
            f'{numeric_code} = c."SubdivisionCode"',
        ),
    }
    for field in HIERARCHY_FIELDS:
        metrics[f"{field.lower()}_non_null"] = _scalar(
            connection, f'SELECT COUNT("{field}") FROM {table}'
        )
    return metrics


def _court_metrics(connection, schema: str) -> dict[str, dict[str, int]]:
    cases = _quoted(schema, "Cases")
    candidates = {
        "Courts.CourtId": (_quoted(schema, "Courts"), '"CourtId"', '"CourtName"', False),
        "NameofCourts_Auto.CourtID": (
            _quoted(schema, "NameofCourts_Auto"), '"CourtID"', '"NameofCourt"', True
        ),
        "NameofCourts_Auto.ID": (
            _quoted(schema, "NameofCourts_Auto"), '"ID"', '"NameofCourt"', True
        ),
        "NameofCourts_Auto.CourtCode": (
            _quoted(schema, "NameofCourts_Auto"), '"CourtCode"', '"NameofCourt"', True
        ),
    }
    results: dict[str, dict[str, int]] = {}
    for label, (table, key, name, is_text_key) in candidates.items():
        equality = (
            "CASE WHEN REGEXP_LIKE(TRIM(h." + key + "), '^[0-9]+$') "
            "THEN TO_NUMBER(TRIM(h." + key + ")) END = c.\"CourtId\""
            if is_text_key
            else 'h."CourtId" = c."CourtId"'
        )
        results[label] = {
            "rows": _scalar(connection, f"SELECT COUNT(*) FROM {table}"),
            "key_non_null": _scalar(connection, f"SELECT COUNT({key}) FROM {table}"),
            "key_distinct": _scalar(
                connection, f"SELECT COUNT(DISTINCT {key}) FROM {table}"
            ),
            "key_duplicate_groups": _scalar(
                connection,
                f"SELECT COUNT(*) FROM (SELECT {key} FROM {table} "
                f"WHERE {key} IS NOT NULL GROUP BY {key} HAVING COUNT(*) > 1)",
            ),
            "name_non_null": _scalar(
                connection, f"SELECT COUNT({name}) FROM {table}"
            ),
            "cases_matching": _scalar(
                connection,
                f'SELECT COUNT(*) FROM {cases} c WHERE c."CourtId" IS NOT NULL '
                f"AND EXISTS (SELECT 1 FROM {table} h WHERE {equality})",
            ),
            "joined_case_rows": _scalar(
                connection,
                f"SELECT COUNT(*) FROM {cases} c JOIN {table} h ON {equality}",
            ),
        }
    return results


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
            hierarchy_results = {
                name: _hierarchy_metrics(connection, schema, name)
                for name in HIERARCHY_TABLES
            }
            court_results = _court_metrics(connection, schema)
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Pending Cases lookup validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Pending Cases lookup validation")
    print(f"Schema: {schema}")
    print("Aggregate counts only; no business values or rows are returned.")
    for table_name, metrics in hierarchy_results.items():
        print(f"\n{table_name}")
        for label, value in metrics.items():
            print(f"  {label}: {value}")
        matched = metrics["cases_matching_subdivision_code"]
        joined = metrics["joined_case_rows"]
        unique = metrics["subdivision_code_duplicate_groups"] == 0
        print(f"  subdivision_code_unique: {unique}")
        print(f"  case_join_has_no_fanout: {matched == joined}")

    print("\nCOURT NAME CANDIDATES")
    for candidate, metrics in court_results.items():
        print(f"\n{candidate}")
        for label, value in metrics.items():
            print(f"  {label}: {value}")
        print(
            "  join_has_no_fanout: "
            f'{metrics["cases_matching"] == metrics["joined_case_rows"]}'
        )

    print(
        "\nReview key uniqueness, case coverage, label completeness and business "
        "semantics before enabling any lookup relationship."
    )
    print("Read-only transaction guard was enabled; no writes were attempted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
)",
        ),
        "subdivision_code_distinct": _scalar(
            connection, f"SELECT COUNT(DISTINCT {code}) FROM {table}"
        ),
        "subdivision_code_duplicate_groups": _scalar(
            connection,
            f"SELECT COUNT(*) FROM (SELECT {code} FROM {table} "
            f"WHERE {code} IS NOT NULL GROUP BY {code} HAVING COUNT(*) > 1)",
        ),
        "cases_rows": _scalar(connection, f"SELECT COUNT(*) FROM {cases}"),
        "cases_subdivision_code_non_null": _scalar(
            connection, f'SELECT COUNT("SubdivisionCode") FROM {cases}'
        ),
        "cases_matching_subdivision_code": _scalar(
            connection,
            f'SELECT COUNT(*) FROM {cases} c WHERE c."SubdivisionCode" IS NOT NULL '
            f"AND EXISTS (SELECT 1 FROM {table} h WHERE "
            f'{numeric_code} = c."SubdivisionCode")',
        ),
        "joined_case_rows": _scalar(
            connection,
            f"SELECT COUNT(*) FROM {cases} c JOIN {table} h ON "
            f'{numeric_code} = c."SubdivisionCode"',
        ),
    }
    for field in HIERARCHY_FIELDS:
        metrics[f"{field.lower()}_non_null"] = _scalar(
            connection, f'SELECT COUNT("{field}") FROM {table}'
        )
    return metrics


def _court_metrics(connection, schema: str) -> dict[str, dict[str, int]]:
    cases = _quoted(schema, "Cases")
    candidates = {
        "Courts.CourtId": (_quoted(schema, "Courts"), '"CourtId"', '"CourtName"', False),
        "NameofCourts_Auto.CourtID": (
            _quoted(schema, "NameofCourts_Auto"), '"CourtID"', '"NameofCourt"', True
        ),
        "NameofCourts_Auto.ID": (
            _quoted(schema, "NameofCourts_Auto"), '"ID"', '"NameofCourt"', True
        ),
        "NameofCourts_Auto.CourtCode": (
            _quoted(schema, "NameofCourts_Auto"), '"CourtCode"', '"NameofCourt"', True
        ),
    }
    results: dict[str, dict[str, int]] = {}
    for label, (table, key, name, is_text_key) in candidates.items():
        equality = (
            "CASE WHEN REGEXP_LIKE(TRIM(h." + key + "), '^[0-9]+$') "
            "THEN TO_NUMBER(TRIM(h." + key + ")) END = c.\"CourtId\""
            if is_text_key
            else 'h."CourtId" = c."CourtId"'
        )
        results[label] = {
            "rows": _scalar(connection, f"SELECT COUNT(*) FROM {table}"),
            "key_non_null": _scalar(connection, f"SELECT COUNT({key}) FROM {table}"),
            "key_distinct": _scalar(
                connection, f"SELECT COUNT(DISTINCT {key}) FROM {table}"
            ),
            "key_duplicate_groups": _scalar(
                connection,
                f"SELECT COUNT(*) FROM (SELECT {key} FROM {table} "
                f"WHERE {key} IS NOT NULL GROUP BY {key} HAVING COUNT(*) > 1)",
            ),
            "name_non_null": _scalar(
                connection, f"SELECT COUNT({name}) FROM {table}"
            ),
            "cases_matching": _scalar(
                connection,
                f'SELECT COUNT(*) FROM {cases} c WHERE c."CourtId" IS NOT NULL '
                f"AND EXISTS (SELECT 1 FROM {table} h WHERE {equality})",
            ),
            "joined_case_rows": _scalar(
                connection,
                f"SELECT COUNT(*) FROM {cases} c JOIN {table} h ON {equality}",
            ),
        }
    return results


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
            hierarchy_results = {
                name: _hierarchy_metrics(connection, schema, name)
                for name in HIERARCHY_TABLES
            }
            court_results = _court_metrics(connection, schema)
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Pending Cases lookup validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Pending Cases lookup validation")
    print(f"Schema: {schema}")
    print("Aggregate counts only; no business values or rows are returned.")
    for table_name, metrics in hierarchy_results.items():
        print(f"\n{table_name}")
        for label, value in metrics.items():
            print(f"  {label}: {value}")
        matched = metrics["cases_matching_subdivision_code"]
        joined = metrics["joined_case_rows"]
        unique = metrics["subdivision_code_duplicate_groups"] == 0
        print(f"  subdivision_code_unique: {unique}")
        print(f"  case_join_has_no_fanout: {matched == joined}")

    print("\nCOURT NAME CANDIDATES")
    for candidate, metrics in court_results.items():
        print(f"\n{candidate}")
        for label, value in metrics.items():
            print(f"  {label}: {value}")
        print(
            "  join_has_no_fanout: "
            f'{metrics["cases_matching"] == metrics["joined_case_rows"]}'
        )

    print(
        "\nReview key uniqueness, case coverage, label completeness and business "
        "semantics before enabling any lookup relationship."
    )
    print("Read-only transaction guard was enabled; no writes were attempted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
