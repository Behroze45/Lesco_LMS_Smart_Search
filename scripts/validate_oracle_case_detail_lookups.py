"""Validate Case Details lookup candidate keys and case-reference coverage.

Only aggregate counts are returned. No business values/rows are printed,
no schema objects are modified, and no search mapping or join is enabled.
"""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def _scalar(connection, statement: str) -> int:
    return int(connection.execute(text(statement)).scalar_one())


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle before running this validator.")
        return 2

    schema = settings.oracle_schema
    if not schema or not schema.replace("_", "").isalnum():
        print("ERROR: ORACLE_SCHEMA must be configured to a safe schema name.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    q = f'"{schema}"'
    # Table and column identifiers are fixed reviewed candidates; only the
    # schema identifier comes from validated local configuration.
    queries = {
        "Cases rows": f'SELECT COUNT(*) FROM {q}."Cases"',
        "CaseStatus rows": f'SELECT COUNT(*) FROM {q}."CaseStatus"',
        "CaseStatus key non-null": f'SELECT COUNT("CaseStatusId") FROM {q}."CaseStatus"',
        "CaseStatus distinct keys": f'SELECT COUNT(DISTINCT "CaseStatusId") FROM {q}."CaseStatus"',
        "CaseStatus duplicate key groups": (
            f'SELECT COUNT(*) FROM (SELECT "CaseStatusId" FROM {q}."CaseStatus" '
            'WHERE "CaseStatusId" IS NOT NULL GROUP BY "CaseStatusId" HAVING COUNT(*) > 1)'
        ),
        "Cases CaseStatusId non-null": f'SELECT COUNT("CaseStatusId") FROM {q}."Cases"',
        "Cases CaseStatusId matched": (
            f'SELECT COUNT(*) FROM {q}."Cases" c WHERE c."CaseStatusId" IS NOT NULL '
            f'AND EXISTS (SELECT 1 FROM {q}."CaseStatus" l WHERE l."CaseStatusId" = c."CaseStatusId")'
        ),
        "NatureOfCase rows": f'SELECT COUNT(*) FROM {q}."NatureOfCase"',
        "NatureOfCase key non-null": f'SELECT COUNT("NatureOfCaseId") FROM {q}."NatureOfCase"',
        "NatureOfCase distinct keys": f'SELECT COUNT(DISTINCT "NatureOfCaseId") FROM {q}."NatureOfCase"',
        "NatureOfCase duplicate key groups": (
            f'SELECT COUNT(*) FROM (SELECT "NatureOfCaseId" FROM {q}."NatureOfCase" '
            'WHERE "NatureOfCaseId" IS NOT NULL GROUP BY "NatureOfCaseId" HAVING COUNT(*) > 1)'
        ),
        "Cases NatureOfCaseId non-null": f'SELECT COUNT("NatureOfCaseId") FROM {q}."Cases"',
        "Cases NatureOfCaseId matched": (
            f'SELECT COUNT(*) FROM {q}."Cases" c WHERE c."NatureOfCaseId" IS NOT NULL '
            f'AND EXISTS (SELECT 1 FROM {q}."NatureOfCase" l WHERE l."NatureOfCaseId" = c."NatureOfCaseId")'
        ),
        "NatureOfDispute rows": f'SELECT COUNT(*) FROM {q}."NatureOfDispute"',
        "NatureOfDispute key non-null": f'SELECT COUNT("NatureOfDisputeId") FROM {q}."NatureOfDispute"',
        "NatureOfDispute distinct keys": f'SELECT COUNT(DISTINCT "NatureOfDisputeId") FROM {q}."NatureOfDispute"',
        "NatureOfDispute duplicate key groups": (
            f'SELECT COUNT(*) FROM (SELECT "NatureOfDisputeId" FROM {q}."NatureOfDispute" '
            'WHERE "NatureOfDisputeId" IS NOT NULL GROUP BY "NatureOfDisputeId" HAVING COUNT(*) > 1)'
        ),
        "Cases NatureOfDisputeId non-null": f'SELECT COUNT("NatureOfDisputeId") FROM {q}."Cases"',
        "Cases NatureOfDisputeId matched": (
            f'SELECT COUNT(*) FROM {q}."Cases" c WHERE c."NatureOfDisputeId" IS NOT NULL '
            f'AND EXISTS (SELECT 1 FROM {q}."NatureOfDispute" l WHERE l."NatureOfDisputeId" = c."NatureOfDisputeId")'
        ),
        "NatureOfCase distinct CaseTypeId": (
            f'SELECT COUNT(DISTINCT "CaseTypeId") FROM {q}."NatureOfCase" WHERE "CaseTypeId" IS NOT NULL'
        ),
        "NatureOfDispute distinct CaseTypeId": (
            f'SELECT COUNT(DISTINCT "CaseTypeId") FROM {q}."NatureOfDispute" WHERE "CaseTypeId" IS NOT NULL'
        ),
        "Courts rows": f'SELECT COUNT(*) FROM {q}."Courts"',
        "Courts CourtId non-null": f'SELECT COUNT("CourtId") FROM {q}."Courts"',
        "Courts distinct CourtId": f'SELECT COUNT(DISTINCT "CourtId") FROM {q}."Courts"',
        "Courts duplicate CourtId groups": (
            f'SELECT COUNT(*) FROM (SELECT "CourtId" FROM {q}."Courts" WHERE "CourtId" IS NOT NULL '
            'GROUP BY "CourtId" HAVING COUNT(*) > 1)'
        ),
        "Cases CourtId non-null": f'SELECT COUNT("CourtId") FROM {q}."Cases"',
        "Cases CourtId matched": (
            f'SELECT COUNT(*) FROM {q}."Cases" c WHERE c."CourtId" IS NOT NULL '
            f'AND EXISTS (SELECT 1 FROM {q}."Courts" l WHERE l."CourtId" = c."CourtId")'
        ),
        "Offices rows": f'SELECT COUNT(*) FROM {q}."Offices"',
        "Offices OfficeId non-null": f'SELECT COUNT("OfficeId") FROM {q}."Offices"',
        "Offices distinct OfficeId": f'SELECT COUNT(DISTINCT "OfficeId") FROM {q}."Offices"',
        "Offices duplicate OfficeId groups": (
            f'SELECT COUNT(*) FROM (SELECT "OfficeId" FROM {q}."Offices" WHERE "OfficeId" IS NOT NULL '
            'GROUP BY "OfficeId" HAVING COUNT(*) > 1)'
        ),
        "Cases OfficeId non-null": f'SELECT COUNT("OfficeId") FROM {q}."Cases"',
        "Cases OfficeId matched": (
            f'SELECT COUNT(*) FROM {q}."Cases" c WHERE c."OfficeId" IS NOT NULL '
            f'AND EXISTS (SELECT 1 FROM {q}."Offices" l WHERE l."OfficeId" = c."OfficeId")'
        ),
        "Cases PartyOfficeId non-null": f'SELECT COUNT("PartyOfficeId") FROM {q}."Cases"',
        "Cases PartyOfficeId matched": (
            f'SELECT COUNT(*) FROM {q}."Cases" c WHERE c."PartyOfficeId" IS NOT NULL '
            f'AND EXISTS (SELECT 1 FROM {q}."Offices" l WHERE l."OfficeId" = c."OfficeId")'
        ),
        "Circle rows": f'SELECT COUNT(*) FROM {q}."Circle"',
        "Circle CircleId non-null": f'SELECT COUNT("CircleId") FROM {q}."Circle"',
        "Circle distinct CircleId": f'SELECT COUNT(DISTINCT "CircleId") FROM {q}."Circle"',
        "Circle duplicate CircleId groups": (
            f'SELECT COUNT(*) FROM (SELECT "CircleId" FROM {q}."Circle" WHERE "CircleId" IS NOT NULL '
            'GROUP BY "CircleId" HAVING COUNT(*) > 1)'
        ),
    }

    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection:
            results = [(label, _scalar(connection, sql)) for label, sql in queries.items()]
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Case Details lookup validation failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Case Details lookup validation")
    print(f"Schema: {schema}")
    print("Aggregate counts only; no business values or rows returned.")
    print("Oracle transaction is read-only; no database objects modified.")
    for label, value in results:
        print(f"  {label}: {value}")
    print("Validation complete. No lookup mapping or join was enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
