"""Discover Oracle-side source candidates for the LMS Pending Cases report.

Reads Oracle dictionary metadata and stored source text only. It never selects
case/proceeding business rows, executes stored routines, or changes the schema.
"""

import re

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

REPORT_TERMS = (
    "PENDING",
    "NEXTheARING",
    "DATEOFHEARING",
    "INSTITUTIONDATE",
    "ADDEDDATETIME",
    "CASESTATUSID",
    "CASEPROCEEDING",
    "CASESTATUS",
    "CASES",
)
SOURCE_LIMIT = 500
MAX_OBJECTS = 80
MAX_LINES_PER_OBJECT = 8


def _owner() -> str:
    return (settings.oracle_schema or "").strip().upper()


def _rows(connection, statement: str, parameters: dict) -> list[dict]:
    result = connection.execute(text(statement), parameters).mappings().all()
    return [
        {str(key).upper(): value for key, value in row.items()}
        for row in result
    ]


def _snippet(value: object) -> str:
    """Bound source output and redact common inline secret assignments."""
    line = " ".join(str(value or "").split())
    line = re.sub(
        r"(?i)(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*(['\"]).*?\2",
        r"\1=<redacted>",
        line,
    )
    return line[:220]


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in your local .env.")
        return 2

    owner = _owner()
    if not owner:
        print("ERROR: ORACLE_SCHEMA must identify the LMS schema owner.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    source_conditions = " OR ".join(
        f"INSTR(UPPER(TEXT), :term_{index}) > 0"
        for index, _ in enumerate(REPORT_TERMS)
    )
    source_parameters = {"owner": owner}
    source_parameters.update(
        {f"term_{index}": term for index, term in enumerate(REPORT_TERMS)}
    )

    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection, connection.begin():
            source = _rows(
                connection,
                f"""
                SELECT NAME, TYPE, LINE, TEXT
                FROM (
                    SELECT NAME, TYPE, LINE, TEXT
                    FROM ALL_SOURCE
                    WHERE OWNER = :owner
                      AND ({source_conditions})
                    ORDER BY TYPE, NAME, LINE
                )
                WHERE ROWNUM <= :row_limit
                """,
                {**source_parameters, "row_limit": SOURCE_LIMIT},
            )
            views = _rows(
                connection,
                """
                SELECT VIEW_NAME, TEXT
                FROM ALL_VIEWS
                WHERE OWNER = :owner
                ORDER BY VIEW_NAME
                """,
                {"owner": owner},
            )
            materialized_views = _rows(
                connection,
                """
                SELECT MVIEW_NAME, QUERY
                FROM ALL_MVIEWS
                WHERE OWNER = :owner
                ORDER BY MVIEW_NAME
                """,
                {"owner": owner},
            )
            dependencies = _rows(
                connection,
                """
                SELECT NAME, TYPE, REFERENCED_NAME, REFERENCED_TYPE,
                       DEPENDENCY_TYPE
                FROM ALL_DEPENDENCIES
                WHERE OWNER = :owner
                  AND REFERENCED_NAME IN (
                      'CASES', 'CASEPROCEEDING', 'CASESTATUS'
                  )
                ORDER BY NAME, REFERENCED_NAME
                """,
                {"owner": owner},
            )
            triggers = _rows(
                connection,
                """
                SELECT TRIGGER_NAME, TABLE_NAME, STATUS, TRIGGERING_EVENT,
                       TRIGGER_TYPE
                FROM ALL_TRIGGERS
                WHERE TABLE_OWNER = :owner
                  AND TABLE_NAME IN (
                      'CASES', 'CASEPROCEEDING', 'CASESTATUS'
                  )
                ORDER BY TABLE_NAME, TRIGGER_NAME
                """,
                {"owner": owner},
            )
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Pending Cases Oracle source discovery failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    grouped: dict[tuple[str, str], list[dict]] = {}
    for row in source:
        grouped.setdefault((row["TYPE"], row["NAME"]), []).append(row)

    print("LESCO LMS Pending Cases Oracle source discovery")
    print(f"Schema owner: {owner}")
    print("Oracle dictionary metadata and stored source only.")
    print("No business rows selected; no PL/SQL routine or report executed.")
    print(f"Source lines matching report terms (capped at {SOURCE_LIMIT}): {len(source)}")
    print(f"Stored objects with matching source: {len(grouped)}")

    print("\nMATCHING STORED SOURCE")
    if not grouped:
        print("  No accessible stored source matched the Pending Cases terms.")
    for (object_type, object_name), lines in sorted(grouped.items())[:MAX_OBJECTS]:
        print(f"  {object_type} {object_name}")
        for row in lines[:MAX_LINES_PER_OBJECT]:
            snippet = _snippet(row["TEXT"])
            if snippet:
                print(f"    line {row['LINE']}: {snippet}")
        if len(lines) > MAX_LINES_PER_OBJECT:
            print(f"    ... {len(lines) - MAX_LINES_PER_OBJECT} additional matching lines")

    print("\nRELATED VIEWS")
    view_matches = 0
    for row in views:
        definition = str(row.get("TEXT") or "")
        hits = tuple(term for term in REPORT_TERMS if term in definition.upper())
        if hits:
            view_matches += 1
            print(f"  VIEW {row['VIEW_NAME']} | terms={', '.join(hits)}")
    if not view_matches:
        print("  No matching view definitions visible.")

    print("\nRELATED MATERIALIZED VIEWS")
    mview_matches = 0
    for row in materialized_views:
        definition = str(row.get("QUERY") or "")
        hits = tuple(term for term in REPORT_TERMS if term in definition.upper())
        if hits:
            mview_matches += 1
            print(f"  MATERIALIZED VIEW {row['MVIEW_NAME']} | terms={', '.join(hits)}")
    if not mview_matches:
        print("  No matching materialized-view definitions visible.")

    print("\nDEPENDENCIES ON CASE TABLES")
    if dependencies:
        for row in dependencies[:MAX_OBJECTS]:
            print(
                f"  {row['TYPE']} {row['NAME']} -> "
                f"{row['REFERENCED_TYPE']} {row['REFERENCED_NAME']} "
                f"({row['DEPENDENCY_TYPE']})"
            )
    else:
        print("  No dependencies on Cases/CaseProceeding/CaseStatus visible.")

    print("\nTRIGGERS ON CASE TABLES")
    if triggers:
        for row in triggers[:MAX_OBJECTS]:
            print(
                f"  {row['TRIGGER_NAME']} ON {row['TABLE_NAME']} | "
                f"{row['STATUS']} | {row['TRIGGER_TYPE']} | "
                f"{row['TRIGGERING_EVENT']}"
            )
    else:
        print("  No triggers on Cases/CaseProceeding/CaseStatus visible.")

    print("\nINTERPRETATION")
    print(
        "A matching source line is a discovery lead, not proof that it powers "
        "the LMS report. Follow dependencies and verify the report entry point."
    )
    print(
        "If no matching source is visible, report logic may reside in the "
        "Laravel/application layer or in an inaccessible schema."
    )
    print(
        "No search routes, fields, predicates, joins, or permissions were changed."
    )
    print("Read-only transaction guard was enabled; no writes were attempted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
