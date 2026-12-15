"""Validate read-only Office lookup keys and candidate references in LMS Oracle.

Aggregate counts only: no business rows are returned and no objects are modified.
Candidate joins are reported as evidence only and are not enabled automatically.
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
            "running this read-only office lookup inspection."
        )
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    schema = settings.oracle_schema
    if not schema or not schema.replace("_", "").isalnum():
        print("ERROR: ORACLE_SCHEMA must be configured to a safe schema name.")
        return 2

    q = f'"{schema}"'
    queries = {
        "Offices total rows": f'SELECT COUNT(*) FROM {q}."Offices"',
        "Offices non-null OfficeId": f'SELECT COUNT("OfficeId") FROM {q}."Offices"',
        "Offices distinct OfficeId": f'SELECT COUNT(DISTINCT "OfficeId") FROM {q}."Offices"',
        "Offices duplicate OfficeId groups": (
            f'SELECT COUNT(*) FROM (SELECT "OfficeId" FROM {q}."Offices" '
            'WHERE "OfficeId" IS NOT NULL GROUP BY "OfficeId" HAVING COUNT(*) > 1)'
        ),
        "OfficeAddress total rows": f'SELECT COUNT(*) FROM {q}."OfficeAddress"',
        "OfficeAddress non-null OfficeAddressId": (
            f'SELECT COUNT("OfficeAddressId") FROM {q}."OfficeAddress"'
        ),
        "OfficeAddress distinct OfficeAddressId": (
            f'SELECT COUNT(DISTINCT "OfficeAddressId") FROM {q}."OfficeAddress"'
        ),
        "OfficeAddress duplicate OfficeAddressId groups": (
            f'SELECT COUNT(*) FROM (SELECT "OfficeAddressId" FROM {q}."OfficeAddress" '
            'WHERE "OfficeAddressId" IS NOT NULL GROUP BY "OfficeAddressId" HAVING COUNT(*) > 1)'
        ),
        "Distinct Cases OfficeId": (
            f'SELECT COUNT(DISTINCT "OfficeId") FROM {q}."Cases" '
            'WHERE "OfficeId" IS NOT NULL'
        ),
        "Cases OfficeId matching Offices.OfficeId": (
            f'SELECT COUNT(DISTINCT c."OfficeId") FROM {q}."Cases" c '
            f'WHERE c."OfficeId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."Offices" o WHERE o."OfficeId" = c."OfficeId")'
        ),
        "Distinct DirectionCaseActions OfficeId": (
            f'SELECT COUNT(DISTINCT "OfficeId") FROM {q}."DirectionCaseActions" '
            'WHERE "OfficeId" IS NOT NULL'
        ),
        "DirectionCaseActions OfficeId matching Offices.OfficeId": (
            f'SELECT COUNT(DISTINCT a."OfficeId") FROM {q}."DirectionCaseActions" a '
            f'WHERE a."OfficeId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."Offices" o WHERE o."OfficeId" = a."OfficeId")'
        ),
        "Distinct TBL_CourtClerk OfficeAddressId": (
            f'SELECT COUNT(DISTINCT "OfficeAddressId") FROM {q}."TBL_CourtClerk" '
            'WHERE "OfficeAddressId" IS NOT NULL'
        ),
        "CourtClerk OfficeAddressId matching OfficeAddress.OfficeAddressId": (
            f'SELECT COUNT(DISTINCT c."OfficeAddressId") FROM {q}."TBL_CourtClerk" c '
            f'WHERE c."OfficeAddressId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."OfficeAddress" a '
            'WHERE a."OfficeAddressId" = c."OfficeAddressId")'
        ),
        "PartyOfficeInstructions total rows": (
            f'SELECT COUNT(*) FROM {q}."PartyOfficeInstructions"'
        ),
        "PartyOfficeInstructions non-null OfficeAddressId rows": (
            f'SELECT COUNT("OfficeAddressId") FROM {q}."PartyOfficeInstructions"'
        ),
        "PartyOfficeInstructions distinct OfficeAddressId": (
            f'SELECT COUNT(DISTINCT "OfficeAddressId") '
            f'FROM {q}."PartyOfficeInstructions" WHERE "OfficeAddressId" IS NOT NULL'
        ),
        "PartyOfficeInstructions rows matching OfficeAddress": (
            f'SELECT COUNT(*) FROM {q}."PartyOfficeInstructions" p '
            f'WHERE p."OfficeAddressId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."OfficeAddress" a '
            'WHERE a."OfficeAddressId" = p."OfficeAddressId")'
        ),
        "PartyOfficeInstructions distinct OfficeAddressId matching OfficeAddress": (
            f'SELECT COUNT(DISTINCT p."OfficeAddressId") '
            f'FROM {q}."PartyOfficeInstructions" p '
            f'WHERE p."OfficeAddressId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."OfficeAddress" a '
            'WHERE a."OfficeAddressId" = p."OfficeAddressId")'
        ),
        "MultiOfcCases total rows": (
            f'SELECT COUNT(*) FROM {q}."MultiOfcCases"'
        ),
        "MultiOfcCases non-null CaseId rows": (
            f'SELECT COUNT("CaseId") FROM {q}."MultiOfcCases"'
        ),
        "MultiOfcCases distinct CaseId": (
            f'SELECT COUNT(DISTINCT "CaseId") FROM {q}."MultiOfcCases" '
            'WHERE "CaseId" IS NOT NULL'
        ),
        "MultiOfcCases rows matching Cases": (
            f'SELECT COUNT(*) FROM {q}."MultiOfcCases" m '
            f'WHERE m."CaseId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."Cases" c WHERE c."CaseId" = m."CaseId")'
        ),
        "MultiOfcCases distinct CaseId matching Cases": (
            f'SELECT COUNT(DISTINCT m."CaseId") FROM {q}."MultiOfcCases" m '
            f'WHERE m."CaseId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."Cases" c WHERE c."CaseId" = m."CaseId")'
        ),
        "Distinct MultiOfcCases OfficeAddressId": (
            f'SELECT COUNT(DISTINCT "OfficeAddressId") FROM {q}."MultiOfcCases" '
            'WHERE "OfficeAddressId" IS NOT NULL'
        ),
        "MultiOfcCases OfficeAddressId matching OfficeAddress.OfficeAddressId": (
            f'SELECT COUNT(DISTINCT m."OfficeAddressId") FROM {q}."MultiOfcCases" m '
            f'WHERE m."OfficeAddressId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."OfficeAddress" a '
            'WHERE a."OfficeAddressId" = m."OfficeAddressId")'
        ),
    }

    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection:
            results = [
                (label, _scalar(connection, sql))
                for label, sql in queries.items()
            ]
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Read-only office lookup validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS office lookup key validation")
    print(f"Schema: {schema}")
    print("Aggregate counts only; no business rows returned.")
    print("Oracle transaction is read-only; no objects modified.")
    for label, value in results:
        print(f"  {label}: {value}")
    print(
        "Inspection complete. No Office search mapping or join was enabled."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
