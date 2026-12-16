""""Inspect reviewed Case Details lookup labels and classification values.

This reads only small lookup tables, not case/business records. It does not
modify Oracle objects or enable any Smart Search mapping.
"""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle before running this inspector.")
        return 2

    schema = settings.oracle_schema
    if not schema or not schema.replace("_", "").isalnum():
        print("ERROR: ORACLE_SCHEMA must be configured to a safe schema name.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    owner = f'"{schema}"'
    lookup_queries = (
        (
            "CaseStatus",
            (
                f'SELECT "CaseStatusId", "CaseStatusName", "Status" '
                f'FROM {owner}."CaseStatus" ORDER BY "CaseStatusId"'
            ),
            ("CaseStatusId", "CaseStatusName", "Status"),
        ),
        (
            "NatureOfCase",
            (
                f'SELECT "NatureOfCaseId", "NatureOfCaseName", "CaseTypeId", "Status" '
                f'FROM {owner}."NatureOfCase" ORDER BY "CaseTypeId", "NatureOfCaseId"'
            ),
            ("NatureOfCaseId", "NatureOfCaseName", "CaseTypeId", "Status"),
        ),
        (
            "NatureOfDispute",
            (
                f'SELECT "NatureOfDisputeId", "NatureOfDisputeName", "CaseTypeId", '
                f'"Status" '
                f'FROM {owner}."NatureOfDispute" '
                f'ORDER BY "CaseTypeId", "NatureOfDisputeId"'
            ),
            ("NatureOfDisputeId", "NatureOfDisputeName", "CaseTypeId", "Status"),
        ),
    )

    try:
        enable_read_only_transactions(engine)
        with engine.connect() as connection:
            snapshots = []
            for table, statement, columns in lookup_queries:
                rows = connection.execute(text(statement)).mappings().all()
                snapshots.append((table, columns, [dict(row) for row in rows]))
    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Lookup inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("LESCO LMS Case Details lookup label inspection")
    print(f"Schema: {schema}")
    print("Read-only lookup data only; no Cases or other business rows queried.")
    print("No Oracle objects modified and no Smart Search mappings enabled.")
    for table, columns, rows in snapshots:
        print(f"\\n{table} ({len(rows)} rows)")
        print(" | ".join(columns))
        for row in rows:
            values = (
                str(row[column]) if row[column] is not None else "NULL"
                for column in columns
            )
            print(" | ".join(values))
    print("\\nInspection complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
