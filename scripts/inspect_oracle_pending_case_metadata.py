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
DATE_CHECKS = {
    "Cases": ("InstitutionDate", "AddedDatetime"),
    "CaseProceeding": ("DateOfHearing",),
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


def _build_date_completeness_statement(table, column):
    """Count populated and NULL dates without returning any business rows."""
    return select(
        func.count().label("total_count"),
        func.count(column).label("populated_count"),
    ).select_from(table)


def _build_case_status_lookup_statement(cases, statuses):
    """Count cases by lookup label using a LEFT OUTER JOIN."""
    status_name = statuses.c.CaseStatusName
    return (
        select(
            cases.c.CaseStatusId.label("status_id"),
            status_name.label("status_name"),
            func.count().label("case_count"),
        )
        .select_from(
            cases.outerjoin(
                statuses,
                cases.c.CaseStatusId == statuses.c.CaseStatusId,
            )
        )
        .group_by(cases.c.CaseStatusId, status_name)
        .order_by(func.count().desc(), cases.c.CaseStatusId)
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
                    rows = connection.execute(
                        _build_status_statement(column, table)
                    ).all()
                    print(f"  {table_name}.{column_name}:")
                    if not rows:
                        print("    (no groups)")
                    for value, count in rows:
                        display_value = "(NULL)" if value is None else _safe_label(value)
                        print(f"    {display_value}: {int(count)}")
                    if len(rows) == MAX_STATUS_GROUPS:
                        print(f"    (capped at {MAX_STATUS_GROUPS} groups)")

            if "CaseStatus" in tables and "CaseStatusId" in tables["Cases"].c:
                print("\nCases joined to CaseStatus lookup (aggregate only):")
                rows = connection.execute(
                    _build_case_status_lookup_statement(
                        tables["Cases"],
                        tables["CaseStatus"],
                    )
                ).all()
                for status_id, status_name, count in rows:
                    display_id = "(NULL)" if status_id is None else str(status_id)
                    print(
                        f"  ID {display_id} — "
                        f"{_safe_label(status_name) if status_name is not None else '(NO LOOKUP MATCH)'}: "
                        f"{int(count)}"
                    )

            print("\nDate field completeness (total / populated / NULL):")
            for table_name, column_names in DATE_CHECKS.items():
                table = tables.get(table_name)
                if table is None:
                    continue
                for column_name in column_names:
                    if column_name not in table.c:
                        print(f"  {table_name}.{column_name}: column not found")
                        continue
                    total, populated = connection.execute(
                        _build_date_completeness_statement(
                            table,
                            table.c[column_name],
                        )
                    ).one()
                    print(
                        f"  {table_name}.{column_name}: {int(total)} / "
                        f"{int(populated)} / {int(total - populated)}"
                    )

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Pending Cases metadata/aggregate inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("\nInspection complete.")
    print("Aggregates describe stored values only; they do NOT establish")
    print("the Pending Cases report predicate or date-boundary semantics.")
    print("No writes were attempted; the Oracle read-only transaction guard was enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
