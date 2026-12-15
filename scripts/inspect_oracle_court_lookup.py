"""Validate candidate court lookup keys against live LMS data.

Uses bounded aggregate/count queries only. It does not return business rows,
modify database objects, or enable any search entity or join.
"""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def _scalar(connection, statement: str) -> int:
    return int(connection.execute(text(statement)).scalar_one())


def main() -> int:
    if settings.database_type != "oracle":
        print(
            "ERROR: Set DATABASE_TYPE=oracle in your local .env before "
            "running this read-only court lookup inspection."
        )
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    schema = settings.oracle_schema
    if not schema or not schema.replace("_", "").isalnum():
        print("ERROR: ORACLE_SCHEMA must be configured to a safe schema name.")
        return 2

    # The schema name comes from local configuration; table/column identifiers
    # below are fixed reviewed names. Every transaction is explicitly read-only.
    q = f'"{schema}"'
    queries = {
        "Courts total rows": f'SELECT COUNT(*) FROM {q}."Courts"',
        "Courts non-null CourtId": f'SELECT COUNT("CourtId") FROM {q}."Courts"',
        "Courts distinct CourtId": f'SELECT COUNT(DISTINCT "CourtId") FROM {q}."Courts"',
        "Courts duplicate CourtId groups": (
            f'SELECT COUNT(*) FROM (SELECT "CourtId" FROM {q}."Courts" '
            'WHERE "CourtId" IS NOT NULL GROUP BY "CourtId" HAVING COUNT(*) > 1)'
        ),
        "Cases total rows": f'SELECT COUNT(*) FROM {q}."Cases"',
        "Cases non-null CourtId": f'SELECT COUNT("CourtId") FROM {q}."Cases"',
        "Cases distinct CourtId": f'SELECT COUNT(DISTINCT "CourtId") FROM {q}."Cases"',
        "Distinct Cases CourtId matching Courts": (
            f'SELECT COUNT(DISTINCT c."CourtId") FROM {q}."Cases" c '
            f'WHERE c."CourtId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."Courts" t WHERE t."CourtId" = c."CourtId")'
        ),
        "NameofCourts_Auto total rows": (
            f'SELECT COUNT(*) FROM {q}."NameofCourts_Auto"'
        ),
        "NameofCourts_Auto non-null AutoNo": (
            f'SELECT COUNT("AutoNo") FROM {q}."NameofCourts_Auto"'
        ),
        "NameofCourts_Auto distinct AutoNo": (
            f'SELECT COUNT(DISTINCT "AutoNo") FROM {q}."NameofCourts_Auto"'
        ),
        "NameofCourts_Auto duplicate AutoNo groups": (
            f'SELECT COUNT(*) FROM (SELECT "AutoNo" FROM {q}."NameofCourts_Auto" '
            'WHERE "AutoNo" IS NOT NULL GROUP BY "AutoNo" HAVING COUNT(*) > 1)'
        ),
        "NameofCourts_Auto non-null CourtID": (
            f'SELECT COUNT("CourtID") FROM {q}."NameofCourts_Auto"'
        ),
        "NameofCourts_Auto distinct CourtID": (
            f'SELECT COUNT(DISTINCT "CourtID") FROM {q}."NameofCourts_Auto"'
        ),
        "NameofCourts_Auto duplicate CourtID groups": (
            f'SELECT COUNT(*) FROM (SELECT "CourtID" FROM {q}."NameofCourts_Auto" '
            'WHERE "CourtID" IS NOT NULL GROUP BY "CourtID" HAVING COUNT(*) > 1)'
        ),
        "Distinct Cases CourtId matching NameofCourts_Auto.CourtID": (
            f'SELECT COUNT(DISTINCT c."CourtId") FROM {q}."Cases" c '
            f'WHERE c."CourtId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."NameofCourts_Auto" a '
            'WHERE TRIM(a."CourtID") = TO_CHAR(c."CourtId"))'
        ),
    }

    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection:
            results = [(label, _scalar(connection, sql)) for label, sql in queries.items()]
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Read-only court lookup validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS court lookup key validation")
    print(f"Schema: {schema}")
    print("Aggregate counts only; no business rows returned.")
    print("Oracle transaction is read-only; no objects modified.")
    for label, value in results:
        print(f"  {label}: {value}")
    print("Inspection complete. No search mapping or join was enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
