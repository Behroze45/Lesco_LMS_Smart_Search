"""Inspect Case Management date metadata and status distributions safely.

The script reads Oracle metadata and bounded GROUP BY aggregates only. It never
selects case identifiers, case numbers, party names, remarks, or other case
business records. It does not infer or approve any report predicate.
"""

from sqlalchemy import MetaData, Table, func, inspect, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

TABLES = ("Cases", "CaseProceeding", "CaseStatus")
STATUS_COLUMNS = {
    "Cases": ("Status", "CaseStatusId"),
    "CaseProceeding": ("CaseStatusId", "HearingDateStatus"),
    "CaseStatus": ("CaseStatusId", "CaseStatusName", "Status"),
}
MAX_STATUS_GROUPS = 50


def _safe_label(value: object) -> str:
    """Keep aggregate labels on one line and bounded in length."""
    return str(value).replace("\r", " ").replace("\n", " ")[:80]


def _build_status_statement(column, table):
    """Build a bounded aggregate using Oracle-safe, non-reserved aliases."""
    return (
        select(
            column.label("status_value"),
            func.count().label("row_count"),
        )
        .select_from(table)
        .group_by(column)
        .order_by(func.count().desc(), column)
        .limit(MAX_STATUS_GROUPS)
    )


def main() -> int:
    if settings.database_type != "oracle":
        print("ERROR: Set DATABASE_TYPE=oracle in your local .env.")
        return 2
    if not settings.oracle_schema:
        print("ERROR: ORACLE_SCHEMA must identify the read-only LMS schema.")
        return 2

    from app.database.connection import engine
    from app.database.oracle_metadata import enable_read_only_transactions

    try:
        inspector = inspect(engine)
        available = set(inspector.get_table_names(schema=settings.oracle_schema))
        selected = tuple(name for name in TABLES if name in available)
        missing = tuple(name for name in TABLES if name not in available)
        if "Cases" not in selected:
            print("ERROR: Required table Cases was not found in ORACLE_SCHEMA.")
            return 1

        metadata = MetaData()
        enable_read_only_transactions(engine)

        with engine.connect() as connection, connection.begin():
            tables = {
                name: Table(
                    name,
                    metadata,
                    schema=settings.oracle_schema,
                    autoload_with=connection,
                )
                for name in selected
            }

            print("LESCO LMS Pending Cases investigation")
            print("Read-only metadata and aggregate counts only.")
            print("No case IDs, case numbers, names, remarks, or row details are displayed.")
            if missing:
                print(f"Tables not found in configured schema: {', '.join(missing)}")

            print("\nDate/time columns (metadata only):")
            for table_name in ("Cases", "CaseProceeding"):
                table = tables.get(table_name)
                if table is None:
                    continue
                date_columns = [
                    (column.name, str(column.type))
                    for column in table.columns
                    if any(
                        token in str(column.type).upper()
                        for token in ("DATE", "TIMESTAMP")
                    )
                ]
                print(f"  {table_name}:")
                if not date_columns:
                    print("    (no DATE/TIMESTAMP columns found)")
                for column_name, data_type in date_columns:
                    print(f"    {column_name}: {data_type}")

            print("\nStatus distributions (value + count; maximum 50 groups each):")
            for table_name, column_names in STATUS_COLUMNS.items():
                table = tables.get(table_name)
                if table is None:
                    continue
                for column_name in column_names:
                    if column_name not in table.c:
                        print(f"  {table_name}.{column_name}: column not found")
                        continue
                    column = table.c[column_name]
                    statement = _build_status_statement(column, table)
                    rows = connection.execute(statement).all()
                    print(f"  {table_name}.{column_name}:")
                    if not rows:
                        print("    (no groups)")
                    for value, count in rows:
                        display_value = "(NULL)" if value is None else _safe_label(value)
                        print(f"    {display_value}: {int(count)}")
                    if len(rows) == MAX_STATUS_GROUPS:
                        print(f"    (capped at {MAX_STATUS_GROUPS} groups)")

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Pending Cases metadata/aggregate inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("\nInspection complete.")
    print("These aggregates describe stored values only; they do NOT establish")
    print("the Pending Cases report predicate or its date-boundary semantics.")
    print("No writes were attempted; the Oracle read-only transaction guard was enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
