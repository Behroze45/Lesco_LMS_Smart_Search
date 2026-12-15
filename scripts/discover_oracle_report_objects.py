"""Discover Oracle report-generating objects for billing and meter reports.

Reads Oracle dictionary metadata and stored source text only. It does not select
business rows, execute report procedures, modify objects, or enable search routes.
"""

from collections import defaultdict

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

DOMAIN_TERMS = (
    "METER",
    "READING",
    "READDATE",
    "BILL",
    "BILLING",
    "BILL_CYCLE",
    "BILLCYCLE",
    "BILLMONTH",
    "TARIFF",
    "KWH",
    "KVARH",
    "FPA",
    "FUEL",
    "ARREARS",
    "SUBSIDY",
    "RECEIVABLE",
    "PAYABLE",
    "DEFERRED",
    "INSTALLMENT",
    "INSTALMENT",
    "SURCHARGE",
    "LPS",
    "MULTIPLIER",
    "CONSUMER",
    "CUSTOMER",
    "REFERENCE",
    "UNITS",
    "PRESENT",
    "PREVIOUS",
    "OPENING",
    "ADJUSTMENT",
    "DUE_DATE",
    "DUEDATE",
)

MAX_OBJECTS = 100
MAX_SOURCE_MATCHES = 80
MAX_COLUMNS_PER_VIEW = 35


def _contains_domain_term(value: str) -> tuple[str, ...]:
    upper_value = value.upper()
    return tuple(term for term in DOMAIN_TERMS if term in upper_value)


def _owner() -> str:
    return (settings.oracle_schema or "").strip().upper()


def _dictionary_rows(connection, statement: str, parameters: dict):
    rows = connection.execute(text(statement), parameters).mappings().all()
    # Oracle drivers may expose dictionary column labels with different case.
    # Normalize labels so ALL_* dictionary queries behave consistently.
    return [
        {str(key).upper(): value for key, value in row.items()}
        for row in rows
    ]


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this read-only discovery."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine

    owner = _owner()
    if not owner:
        print("ERROR: ORACLE_SCHEMA must identify the LMS schema owner.")
        return 2

    try:
        with engine.connect() as connection:
            views = _dictionary_rows(
                connection,
                """
                SELECT VIEW_NAME, TEXT
                FROM ALL_VIEWS
                WHERE OWNER = :owner
                ORDER BY VIEW_NAME
                """,
                {"owner": owner},
            )
            materialized_views = _dictionary_rows(
                connection,
                """
                SELECT MVIEW_NAME, QUERY
                FROM ALL_MVIEWS
                WHERE OWNER = :owner
                ORDER BY MVIEW_NAME
                """,
                {"owner": owner},
            )
            synonyms = _dictionary_rows(
                connection,
                """
                SELECT SYNONYM_NAME, TABLE_OWNER, TABLE_NAME, DB_LINK
                FROM ALL_SYNONYMS
                WHERE OWNER = :owner
                ORDER BY SYNONYM_NAME
                """,
                {"owner": owner},
            )
            external_table_inventory = _dictionary_rows(
                connection,
                """
                SELECT OWNER, COUNT(*) AS TABLE_COUNT
                FROM ALL_TABLES
                WHERE OWNER <> :owner
                  AND OWNER NOT IN ('SYS', 'SYSTEM')
                GROUP BY OWNER
                ORDER BY OWNER
                """,
                {"owner": owner},
            )
            external_column_conditions = " OR ".join(
                f"INSTR(UPPER(COLUMN_NAME), :external_term_{index}) > 0"
                for index, _ in enumerate(DOMAIN_TERMS)
            )
            external_column_parameters = {"owner": owner}
            external_column_parameters.update(
                {
                    f"external_term_{index}": term
                    for index, term in enumerate(DOMAIN_TERMS)
                }
            )
            external_columns = _dictionary_rows(
                connection,
                f"""
                SELECT OWNER, TABLE_NAME, COLUMN_NAME, DATA_TYPE
                FROM ALL_TAB_COLUMNS
                WHERE OWNER <> :owner
                  AND OWNER NOT IN ('SYS', 'SYSTEM')
                  AND ({external_column_conditions})
                ORDER BY OWNER, TABLE_NAME, COLUMN_ID
                """,
                external_column_parameters,
            )
            database_links = _dictionary_rows(
                connection,
                """
                SELECT OWNER, DB_LINK, USERNAME, HOST
                FROM ALL_DB_LINKS
                ORDER BY OWNER, DB_LINK
                """,
                {},
            )
            object_inventory = _dictionary_rows(
                connection,
                """
                SELECT OBJECT_TYPE, COUNT(*) AS OBJECT_COUNT
                FROM ALL_OBJECTS
                WHERE OWNER = :owner
                GROUP BY OBJECT_TYPE
                ORDER BY OBJECT_TYPE
                """,
                {"owner": owner},
            )
            source_inventory = _dictionary_rows(
                connection,
                """
                SELECT TYPE, COUNT(DISTINCT NAME) AS OBJECT_COUNT
                FROM ALL_SOURCE
                WHERE OWNER = :owner
                GROUP BY TYPE
                ORDER BY TYPE
                """,
                {"owner": owner},
            )
            objects = _dictionary_rows(
                connection,
                """
                SELECT OBJECT_NAME, OBJECT_TYPE
                FROM ALL_OBJECTS
                WHERE OWNER = :owner
                  AND OBJECT_TYPE IN (
                      'PROCEDURE', 'FUNCTION', 'PACKAGE', 'PACKAGE BODY',
                      'TRIGGER', 'TYPE', 'TYPE BODY'
                  )
                ORDER BY OBJECT_TYPE, OBJECT_NAME
                """,
                {"owner": owner},
            )

            source_conditions = " OR ".join(
                f"INSTR(UPPER(TEXT), :term_{index}) > 0"
                for index, _ in enumerate(DOMAIN_TERMS)
            )
            source_parameters = {"owner": owner}
            source_parameters.update(
                {
                    f"term_{index}": term
                    for index, term in enumerate(DOMAIN_TERMS)
                }
            )
            source_matches = _dictionary_rows(
                connection,
                f"""
                SELECT NAME, TYPE, LINE, TEXT
                FROM ALL_SOURCE
                WHERE OWNER = :owner
                  AND ({source_conditions})
                ORDER BY TYPE, NAME, LINE
                """,
                source_parameters,
            )

        inspector = inspect(engine)
        view_columns = []
        for row in views:
            view_name = row["VIEW_NAME"]
            columns = inspector.get_columns(view_name, schema=owner)
            matched = [
                (column["name"], str(column["type"]))
                for column in columns
                if _contains_domain_term(column["name"])
            ]
            definition_terms = _contains_domain_term(row.get("TEXT") or "")
            if matched or definition_terms:
                view_columns.append((view_name, matched, definition_terms))

        materialized_view_columns = []
        for row in materialized_views:
            view_name = row["MVIEW_NAME"]
            columns = inspector.get_columns(view_name, schema=owner)
            matched = [
                (column["name"], str(column["type"]))
                for column in columns
                if _contains_domain_term(column["name"])
            ]
            query_matches = _contains_domain_term(row.get("QUERY") or "")
            if matched or query_matches:
                materialized_view_columns.append(
                    (view_name, matched, query_matches)
                )
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Oracle report-object discovery failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    relevant_synonyms = [
        row
        for row in synonyms
        if _contains_domain_term(row["SYNONYM_NAME"])
        or _contains_domain_term(row["TABLE_NAME"])
    ]
    relevant_objects = [
        row
        for row in objects
        if _contains_domain_term(row["OBJECT_NAME"])
    ]

    grouped_source = defaultdict(list)
    for row in source_matches:
        grouped_source[(row["TYPE"], row["NAME"])].append(
            (row["LINE"], (row["TEXT"] or "").strip())
        )

    print("LESCO LMS Oracle report-object discovery")
    print(f"Schema owner: {owner}")
    print("Dictionary metadata and stored source text only.")
    print("No business rows selected; no procedures or report routines executed.")
    print("\nACCESSIBLE NON-LMS TABLE OWNERS")
    if external_table_inventory:
        for row in external_table_inventory:
            print(f"  {row['OWNER']}: {row['TABLE_COUNT']} tables")
    else:
        print("  No non-LMS table owners are visible through ALL_TABLES.")
    print(
        "Potential billing/meter columns in non-LMS schemas: "
        f"{len(external_columns)}"
    )
    for row in external_columns[:200]:
        print(
            f"  {row['OWNER']}.{row['TABLE_NAME']}.{row['COLUMN_NAME']} "
            f"| {row['DATA_TYPE']}"
        )
    if len(external_columns) > 200:
        print(f"  ... {len(external_columns) - 200} additional columns")
    print(f"Database links visible: {len(database_links)}")
    for row in database_links[:50]:
        print(
            f"  {row['OWNER']} | {row['DB_LINK']} | "
            f"username={'set' if row['USERNAME'] else 'none'} | "
            f"host={row['HOST']}"
        )
    if len(database_links) > 50:
        print(f"  ... {len(database_links) - 50} additional database links")

    print(f"Views inspected: {len(views)}")
    print(f"Views with report-related column names: {len(view_columns)}")
    print(
        "Materialized views inspected: "
        f"{len(materialized_views)}"
    )
    print(
        "Materialized views with relevant columns/query terms: "
        f"{len(materialized_view_columns)}"
    )
    print(f"LMS-owned synonyms inspected: {len(synonyms)}")
    print(f"Potentially relevant LMS-owned synonyms: {len(relevant_synonyms)}")
    print("\nLMS OBJECT INVENTORY")
    for row in object_inventory:
        print(f"  {row['OBJECT_TYPE']}: {row['OBJECT_COUNT']}")
    print("\nLMS STORED SOURCE INVENTORY")
    if source_inventory:
        for row in source_inventory:
            print(f"  {row['TYPE']}: {row['OBJECT_COUNT']} objects")
    else:
        print("  No stored PL/SQL source is visible for this schema.")
    print(f"PL/SQL object candidates by name: {len(relevant_objects)}")
    print(f"Stored-source lines matching report terms: {len(source_matches)}")
    print(f"PL/SQL objects with matching source: {len(grouped_source)}")

    print("\nREPORT-RELATED VIEWS")
    for view_name, columns, definition_terms in view_columns[:MAX_OBJECTS]:
        print(f"  VIEW {view_name}")
        if definition_terms:
            print(f"    definition terms: {','.join(definition_terms)}")
        for column_name, data_type in columns[:MAX_COLUMNS_PER_VIEW]:
            print(f"    {column_name} | {data_type}")

    print("\nMATERIALIZED VIEWS")
    for view_name, columns, query_terms in materialized_view_columns[:MAX_OBJECTS]:
        print(f"  MATERIALIZED VIEW {view_name}")
        if query_terms:
            print(f"    query terms: {','.join(query_terms)}")
        for column_name, data_type in columns[:MAX_COLUMNS_PER_VIEW]:
            print(f"    {column_name} | {data_type}")

    print("\nLMS-OWNED SYNONYMS")
    for row in synonyms[:MAX_OBJECTS]:
        target = f"{row['TABLE_OWNER']}.{row['TABLE_NAME']}"
        if row["DB_LINK"]:
            target = f"{target}@{row['DB_LINK']}"
        print(f"  {row['SYNONYM_NAME']} -> {target}")
    if len(synonyms) > MAX_OBJECTS:
        print(f"  ... {len(synonyms) - MAX_OBJECTS} additional LMS-owned synonyms")

    print("\nPOTENTIALLY RELEVANT LMS-OWNED SYNONYMS")
    for row in relevant_synonyms[:MAX_OBJECTS]:
        target = f"{row['TABLE_OWNER']}.{row['TABLE_NAME']}"
        if row["DB_LINK"]:
            target = f"{target}@{row['DB_LINK']}"
        print(f"  {row['SYNONYM_NAME']} -> {target}")

    print("\nPL/SQL OBJECTS MATCHING REPORT TERMS BY NAME")
    for row in relevant_objects[:MAX_OBJECTS]:
        print(f"  {row['OBJECT_TYPE']} {row['OBJECT_NAME']}")

    print("\nPL/SQL OBJECTS WITH MATCHING SOURCE")
    for (object_type, object_name), matches in sorted(grouped_source.items())[
        :MAX_SOURCE_MATCHES
    ]:
        print(f"  {object_type} {object_name} | matching lines={len(matches)}")
        for line_number, source_line in matches[:8]:
            compact_line = " ".join(source_line.split())
            if compact_line:
                print(f"    line {line_number}: {compact_line[:220]}")

    if len(view_columns) > MAX_OBJECTS:
        print(f"  ... {len(view_columns) - MAX_OBJECTS} additional views")
    if len(grouped_source) > MAX_SOURCE_MATCHES:
        print(
            "  ... "
            f"{len(grouped_source) - MAX_SOURCE_MATCHES} additional PL/SQL objects"
        )

    print(
        "\nDiscovery candidates only. A matching name or source line does not "
        "prove that an object powers either report."
    )
    print(
        "No search routes, field permissions, joins, or LLM exposure were enabled."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
