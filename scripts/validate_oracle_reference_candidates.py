"""Validate LMS reference candidate keys and case references using aggregates only.

The script performs bounded aggregate/count queries in a read-only Oracle
transaction. It returns no business rows and does not enable mappings or joins.
"""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def _scalar(connection, statement: str) -> int:
    return int(connection.execute(text(statement)).scalar_one())


def _key_queries(schema: str, table: str, key: str) -> dict[str, str]:
    q = f'"{schema}"'
    t = f'{q}."{table}"'
    return {
        f"{table} total rows": f"SELECT COUNT(*) FROM {t}",
        f"{table} non-null {key}": f'SELECT COUNT("{key}") FROM {t}',
        f"{table} distinct {key}": f'SELECT COUNT(DISTINCT "{key}") FROM {t}',
        f"{table} duplicate {key} groups": (
            f'SELECT COUNT(*) FROM (SELECT "{key}" FROM {t} '
            f'WHERE "{key}" IS NOT NULL GROUP BY "{key}" HAVING COUNT(*) > 1)'
        ),
    }


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in your local .env.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    schema = settings.oracle_schema
    if not schema or not schema.replace("_", "").isalnum():
        print("ERROR: ORACLE_SCHEMA must be configured to a safe schema name.")
        return 2

    q = f'"{schema}"'
    queries: dict[str, str] = {}
    for table, key in (
        ("NatureOfCase", "NatureOfCaseId"),
        ("NatureOfDispute", "NatureOfDisputeId"),
        ("Circle", "CircleId"),
        ("circle", "circleid"),
    ):
        queries.update(_key_queries(schema, table, key))

    queries.update({
        "NatureOfCase non-null CaseTypeId": (
            f'SELECT COUNT("CaseTypeId") FROM {q}."NatureOfCase"'
        ),
        "NatureOfCase distinct CaseTypeId": (
            f'SELECT COUNT(DISTINCT "CaseTypeId") FROM {q}."NatureOfCase" '
            'WHERE "CaseTypeId" IS NOT NULL'
        ),
        "NatureOfDispute non-null CaseTypeId": (
            f'SELECT COUNT("CaseTypeId") FROM {q}."NatureOfDispute"'
        ),
        "NatureOfDispute distinct CaseTypeId": (
            f'SELECT COUNT(DISTINCT "CaseTypeId") FROM {q}."NatureOfDispute" '
            'WHERE "CaseTypeId" IS NOT NULL'
        ),
        "Cases distinct NatureOfCaseId": (
            f'SELECT COUNT(DISTINCT "NatureOfCaseId") FROM {q}."Cases" '
            'WHERE "NatureOfCaseId" IS NOT NULL'
        ),
        "Cases NatureOfCaseId matching NatureOfCase": (
            f'SELECT COUNT(DISTINCT c."NatureOfCaseId") FROM {q}."Cases" c '
            f'WHERE c."NatureOfCaseId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."NatureOfCase" n '
            'WHERE n."NatureOfCaseId" = c."NatureOfCaseId")'
        ),
        "Cases distinct NatureOfDisputeId": (
            f'SELECT COUNT(DISTINCT "NatureOfDisputeId") FROM {q}."Cases" '
            'WHERE "NatureOfDisputeId" IS NOT NULL'
        ),
        "Cases NatureOfDisputeId matching NatureOfDispute": (
            f'SELECT COUNT(DISTINCT c."NatureOfDisputeId") FROM {q}."Cases" c '
            f'WHERE c."NatureOfDisputeId" IS NOT NULL AND EXISTS '
            f'(SELECT 1 FROM {q}."NatureOfDispute" n '
            'WHERE n."NatureOfDisputeId" = c."NatureOfDisputeId")'
        ),
        "Circle uppercase distinct CircleCode": (
            f'SELECT COUNT(DISTINCT "CircleCode") FROM {q}."Circle" '
            'WHERE "CircleCode" IS NOT NULL'
        ),
        "Circle lowercase distinct circlecode": (
            f'SELECT COUNT(DISTINCT "circlecode") FROM {q}."circle" '
            'WHERE "circlecode" IS NOT NULL'
        ),
    })

    results: list[tuple[str, int | None, str | None]] = []
    failures = 0
    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection:
            for label, statement in queries.items():
                try:
                    results.append((label, _scalar(connection, statement), None))
                except SQLAlchemyError as error:
                    failures += 1
                    results.append((label, None, f"{type(error).__name__}: {error.orig}"))
    except (SQLAlchemyError, ValueError) as error:
        print(
            "FAILED: Could not establish read-only Oracle validation. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS reference candidate key and relationship validation")
    print(f"Schema: {schema}")
    print("Aggregate counts only; no business rows returned.")
    print("Oracle transaction is read-only; no objects modified.")
    for label, value, error in results:
        if error:
            print(f"  UNAVAILABLE  {label}: {error}")
        else:
            print(f"  {label}: {value}")
    print("Validation complete. No mapping or join was enabled.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
