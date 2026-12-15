"""Validate CounselEngagements and AreaOfPractice candidates in LMS Oracle.

Aggregate counts only: no business rows are returned and no objects are modified.
Candidate references are evidence only; no search mapping or join is enabled.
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
            "running this read-only Advocate extension inspection."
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
        "CounselEngagements total rows": (
            f'SELECT COUNT(*) FROM {q}."CounselEngagements"'
        ),
        "CounselEngagements non-null EngagementId": (
            f'SELECT COUNT("EngagementId") FROM {q}."CounselEngagements"'
        ),
        "CounselEngagements distinct EngagementId": (
            f'SELECT COUNT(DISTINCT "EngagementId") '
            f'FROM {q}."CounselEngagements"'
        ),
        "CounselEngagements duplicate EngagementId groups": (
            f'SELECT COUNT(*) FROM (SELECT "EngagementId" '
            f'FROM {q}."CounselEngagements" WHERE "EngagementId" IS NOT NULL '
            'GROUP BY "EngagementId" HAVING COUNT(*) > 1)'
        ),
        "CounselEngagements non-null CaseId rows": (
            f'SELECT COUNT("CaseId") FROM {q}."CounselEngagements"'
        ),
        "CounselEngagements distinct CaseId": (
            f'SELECT COUNT(DISTINCT "CaseId") '
            f'FROM {q}."CounselEngagements" WHERE "CaseId" IS NOT NULL'
        ),
        "CounselEngagements rows matching Cases": (
            f'SELECT COUNT(*) FROM {q}."CounselEngagements" e '
            f'WHERE e."CaseId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."Cases" c WHERE c."CaseId" = e."CaseId")'
        ),
        "CounselEngagements distinct CaseId matching Cases": (
            f'SELECT COUNT(DISTINCT e."CaseId") '
            f'FROM {q}."CounselEngagements" e '
            f'WHERE e."CaseId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."Cases" c WHERE c."CaseId" = e."CaseId")'
        ),
        "CounselEngagements non-null AdvocateId rows": (
            f'SELECT COUNT("AdvocateId") FROM {q}."CounselEngagements"'
        ),
        "CounselEngagements distinct AdvocateId": (
            f'SELECT COUNT(DISTINCT "AdvocateId") '
            f'FROM {q}."CounselEngagements" WHERE "AdvocateId" IS NOT NULL'
        ),
        "CounselEngagements rows matching AdvocateInformation": (
            f'SELECT COUNT(*) FROM {q}."CounselEngagements" e '
            f'WHERE e."AdvocateId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."AdvocateInformation" a '
            'WHERE a."AdvocateId" = e."AdvocateId")'
        ),
        "CounselEngagements distinct AdvocateId matching AdvocateInformation": (
            f'SELECT COUNT(DISTINCT e."AdvocateId") '
            f'FROM {q}."CounselEngagements" e '
            f'WHERE e."AdvocateId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."AdvocateInformation" a '
            'WHERE a."AdvocateId" = e."AdvocateId")'
        ),
        "AreaOfPractice total rows": (
            f'SELECT COUNT(*) FROM {q}."AreaOfPractice"'
        ),
        "AreaOfPractice non-null AreaOfPracticeId": (
            f'SELECT COUNT("AreaOfPracticeId") FROM {q}."AreaOfPractice"'
        ),
        "AreaOfPractice distinct AreaOfPracticeId": (
            f'SELECT COUNT(DISTINCT "AreaOfPracticeId") '
            f'FROM {q}."AreaOfPractice"'
        ),
        "AreaOfPractice duplicate ID groups": (
            f'SELECT COUNT(*) FROM (SELECT "AreaOfPracticeId" '
            f'FROM {q}."AreaOfPractice" WHERE "AreaOfPracticeId" IS NOT NULL '
            'GROUP BY "AreaOfPracticeId" HAVING COUNT(*) > 1)'
        ),
        "area_of_practice total rows": (
            f'SELECT COUNT(*) FROM {q}."area_of_practice"'
        ),
        "area_of_practice non-null areaofpracticeid": (
            f'SELECT COUNT("areaofpracticeid") FROM {q}."area_of_practice"'
        ),
        "area_of_practice distinct areaofpracticeid": (
            f'SELECT COUNT(DISTINCT "areaofpracticeid") '
            f'FROM {q}."area_of_practice"'
        ),
        "area_of_practice duplicate ID groups": (
            f'SELECT COUNT(*) FROM (SELECT "areaofpracticeid" '
            f'FROM {q}."area_of_practice" '
            'WHERE "areaofpracticeid" IS NOT NULL '
            'GROUP BY "areaofpracticeid" HAVING COUNT(*) > 1)'
        ),
    }

    results = []
    failures = 0
    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection:
            for label, statement in queries.items():
                try:
                    results.append((label, _scalar(connection, statement), None))
                except SQLAlchemyError as error:
                    # An inaccessible optional candidate must not hide results
                    # already collected for other independent candidates.
                    failures += 1
                    results.append(
                        (label, None, f"{type(error).__name__}: {error.orig}")
                    )
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Could not establish the read-only Oracle inspection. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Advocate extension candidate validation")
    print(f"Schema: {schema}")
    print("Aggregate counts only; no business rows returned.")
    print("Oracle transaction is read-only; no objects modified.")
    for label, value, error in results:
        if error is None:
            print(f"  {label}: {value}")
        else:
            print(f"  UNAVAILABLE  {label}: {error}")
    print(
        "Inspection complete. Unavailable statements are reported individually; "
        "no CounselEngagements/AreaOfPractice mapping or join was enabled."
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
