"""Validate Oracle Documents keys and candidate references using aggregates only.

Document names and paths are never selected for display or sent to the LLM.
This is validation evidence only; it does not enable search mappings or joins.
"""

from sqlalchemy import MetaData, String, Table, cast, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

DOCUMENTS_TABLE = "Documents"
DOCUMENT_TYPE_TABLE = "DocumentType"
CASES_TABLE = "Cases"
DOCUMENT_ID = "DocumentId"
CASE_ID = "CaseId"
DOCUMENT_TYPE_ID = "DocumentTypeId"


def _count(connection, statement) -> int:
    return int(connection.execute(statement).scalar_one() or 0)


def _duplicate_metrics(connection, table: Table, column_name: str) -> tuple[int, int]:
    duplicates = (
        select(
            table.c[column_name].label("duplicate_key"),
            (func.count() - 1).label("duplicate_excess"),
        )
        .where(table.c[column_name].is_not(None))
        .group_by(table.c[column_name])
        .having(func.count() > 1)
        .subquery()
    )
    groups = _count(connection, select(func.count()).select_from(duplicates))
    excess = _count(
        connection,
        select(func.coalesce(func.sum(duplicates.c.duplicate_excess), 0)),
    )
    return groups, excess


def _reference_metrics(
    connection,
    source: Table,
    source_expression,
    target: Table,
    target_expression,
) -> tuple[int, int]:
    non_null = _count(
        connection,
        select(func.count())
        .select_from(source)
        .where(source.c[CASE_ID if source is documents_placeholder else CASE_ID].is_not(None)),
    )
    matched = _count(
        connection,
        select(func.count()).select_from(
            source.join(target, source_expression == target_expression)
        ),
    )
    return non_null, matched


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this validation."
        )
        return 2

    from sqlalchemy import inspect

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=settings.oracle_schema))
        required = {DOCUMENTS_TABLE, DOCUMENT_TYPE_TABLE, CASES_TABLE}
        missing = sorted(required - available)
        if missing:
            print("FAILED: Required Oracle table(s) are missing:")
            for name in missing:
                print(f"  - {name}")
            return 1

        expected = {
            DOCUMENTS_TABLE: {DOCUMENT_ID, CASE_ID, DOCUMENT_TYPE_ID, "DocumentName", "DocumentPath"},
            DOCUMENT_TYPE_TABLE: {DOCUMENT_TYPE_ID},
            CASES_TABLE: {CASE_ID},
        }
        column_sets = {
            name: {
                column["name"]
                for column in inspector.get_columns(name, schema=settings.oracle_schema)
            }
            for name in required
        }
        missing_columns = {
            name: sorted(columns - column_sets[name])
            for name, columns in expected.items()
            if columns - column_sets[name]
        }
        if missing_columns:
            print("REVIEW REQUIRED: Expected Oracle columns were not found.")
            for name, columns in missing_columns.items():
                print(f"  {name}: missing {', '.join(columns)}")
            return 1

        declared_pks = {
            name: tuple(
                inspector.get_pk_constraint(name, schema=settings.oracle_schema).get(
                    "constrained_columns"
                )
                or ()
            )
            for name in required
        }

        enable_read_only_transactions(engine)
        metadata = MetaData()
        with engine.connect() as connection, connection.begin():
            documents = Table(
                DOCUMENTS_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )
            document_types = Table(
                DOCUMENT_TYPE_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )
            cases = Table(
                CASES_TABLE,
                metadata,
                schema=settings.oracle_schema,
                autoload_with=connection,
            )

            document_rows = _count(
                connection, select(func.count()).select_from(documents)
            )
            null_document_ids = _count(
                connection,
                select(func.count())
                .select_from(documents)
                .where(documents.c[DOCUMENT_ID].is_(None)),
            )
            document_id_duplicates = _duplicate_metrics(
                connection, documents, DOCUMENT_ID
            )
            document_type_id_duplicates = _duplicate_metrics(
                connection, document_types, DOCUMENT_TYPE_ID
            )

            case_non_null = _count(
                connection,
                select(func.count())
                .select_from(documents)
                .where(documents.c[CASE_ID].is_not(None)),
            )
            case_matched = _count(
                connection,
                select(func.count()).select_from(
                    documents.join(
                        cases, documents.c[CASE_ID] == cases.c[CASE_ID]
                    )
                ),
            )

            type_non_null = _count(
                connection,
                select(func.count())
                .select_from(documents)
                .where(documents.c[DOCUMENT_TYPE_ID].is_not(None)),
            )
            # The source is NCHAR and the lookup key is NUMBER in the exported
            # schema. Cast both sides to text to avoid unsafe implicit numeric
            # conversion of source values.
            source_type_key = func.trim(
                cast(documents.c[DOCUMENT_TYPE_ID], String(40))
            )
            target_type_key = cast(document_types.c[DOCUMENT_TYPE_ID], String(40))
            type_matched = _count(
                connection,
                select(func.count()).select_from(
                    documents.join(
                        document_types, source_type_key == target_type_key
                    )
                ),
            )

            null_document_names = _count(
                connection,
                select(func.count())
                .select_from(documents)
                .where(documents.c["DocumentName"].is_(None)),
            )
            null_document_paths = _count(
                connection,
                select(func.count())
                .select_from(documents)
                .where(documents.c["DocumentPath"].is_(None)),
            )

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Documents read-only validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Documents read-only validation")
    print("Aggregate counts only; no document names or paths displayed.")
    print(f"Documents rows: {document_rows}")
    print(f"Documents declared PK: {declared_pks[DOCUMENTS_TABLE] or '(none)'}")
    print(f"DocumentId NULL rows: {null_document_ids}")
    print(
        "DocumentId duplicate groups/excess: "
        f"{document_id_duplicates[0]}/{document_id_duplicates[1]}"
    )
    print(
        "DocumentType declared PK: "
        f"{declared_pks[DOCUMENT_TYPE_TABLE] or '(none)'}"
    )
    print(
        "DocumentTypeId duplicate groups/excess: "
        f"{document_type_id_duplicates[0]}/{document_type_id_duplicates[1]}"
    )
    print(
        f"CaseId: non-null={case_non_null}, matched={case_matched}, "
        f"unmatched={case_non_null - case_matched}"
    )
    print(
        f"DocumentTypeId: non-null={type_non_null}, matched={type_matched}, "
        f"unmatched={type_non_null - type_matched}"
    )
    print(f"DocumentName NULL rows: {null_document_names}")
    print(f"DocumentPath NULL rows: {null_document_paths}")
    print(
        "DocumentTypeId comparison used trimmed text because the source and "
        "lookup key datatypes differ (NCHAR vs NUMBER)."
    )
    print("Read-only transaction guard was enabled; no writes were attempted.")
    print(
        "Validation evidence only; it does not enable document search, "
        "path exposure, or joins."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
