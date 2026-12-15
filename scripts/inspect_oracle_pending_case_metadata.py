"""Inspect Case Management date metadata and status distributions safely.

The script reads Oracle metadata and bounded GROUP BY aggregates only. It never
selects case identifiers, case numbers, party names, remarks, or other case
business records. It does not infer or approve any report predicate.
"""

from datetime import date

from sqlalchemy import MetaData, Table, case, exists, func, inspect, select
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


def _build_date_range_summary_statement(table, column, distinct_key=None):
    """Summarize date coverage and range without returning business records."""
    columns = [
        func.count().label("total_rows"),
        func.count(column).label("populated_rows"),
        func.count(func.distinct(column)).label("distinct_dates"),
        func.min(column).label("minimum_date"),
        func.max(column).label("maximum_date"),
    ]
    if distinct_key is not None:
        columns.append(
            func.count(func.distinct(distinct_key)).label("distinct_entities")
        )
    return select(*columns).select_from(table)


def _build_pending_candidate_count_statement(cases):
    """Count non-decision, decision, and NULL case statuses in one aggregate."""
    status_id = cases.c.CaseStatusId
    return select(
        func.count().label("total_cases"),
        func.sum(case((status_id.notin_((10, 11)), 1), else_=0)).label(
            "non_decision_cases"
        ),
        func.sum(case((status_id.in_((10, 11)), 1), else_=0)).label(
            "decision_cases"
        ),
        func.sum(case((status_id.is_(None), 1), else_=0)).label(
            "null_status_cases"
        ),
    ).select_from(cases)



def _build_pending_date_parity_statement(cases, proceedings, start_date, end_date):
    """Compare candidate report date filters using aggregate case counts only.

    The end date is exclusive so the supplied UI end date is inclusive for
    Oracle DATE values that may contain a time component.
    """
    pending_candidate = cases.c.CaseStatusId.notin_((10, 11))
    institution_range = (
        cases.c.InstitutionDate >= start_date
    ) & (cases.c.InstitutionDate < end_date)
    entry_range = (
        cases.c.AddedDatetime >= start_date
    ) & (cases.c.AddedDatetime < end_date)
    hearing_range = (
        (proceedings.c.DateOfHearing >= start_date)
        & (proceedings.c.DateOfHearing < end_date)
    )
    any_hearing_in_range = exists(
        select(1).select_from(proceedings).where(
            (proceedings.c.CaseId == cases.c.CaseId) & hearing_range
        )
    )
    latest_hearing_date = (
        select(func.max(proceedings.c.DateOfHearing))
        .where(proceedings.c.CaseId == cases.c.CaseId)
        .scalar_subquery()
    )
    latest_hearing_in_range = (
        (latest_hearing_date >= start_date)
        & (latest_hearing_date < end_date)
    )

    def count_cases(*conditions):
        statement = select(
            func.count(func.distinct(cases.c.CaseId))
        ).select_from(cases).where(pending_candidate, *conditions)
        return statement.scalar_subquery()

    return select(
        count_cases().label("candidate_baseline"),
        count_cases(institution_range).label("institution_date"),
        count_cases(entry_range).label("entry_date_candidate"),
        count_cases(any_hearing_in_range).label("any_hearing_date"),
        count_cases(latest_hearing_in_range).label("latest_hearing_date"),
        count_cases(institution_range, entry_range).label(
            "institution_and_entry"
        ),
        count_cases(institution_range, entry_range, any_hearing_in_range).label(
            "all_three_any_hearing"
        ),
        count_cases(
            institution_range, entry_range, latest_hearing_in_range
        ).label("all_three_latest_hearing"),
    )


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


def _build_case_proceeding_status_statement(cases, proceedings):
    """Count distinct cases by case status and any linked proceeding status."""
    return (
        select(
            cases.c.CaseStatusId.label("case_status_id"),
            proceedings.c.CaseStatusId.label("proceeding_status_id"),
            func.count(func.distinct(cases.c.CaseId)).label("case_count"),
        )
        .select_from(
            cases.outerjoin(
                proceedings,
                cases.c.CaseId == proceedings.c.CaseId,
            )
        )
        .group_by(cases.c.CaseStatusId, proceedings.c.CaseStatusId)
        .order_by(cases.c.CaseStatusId, proceedings.c.CaseStatusId)
        .limit(MAX_STATUS_GROUPS * MAX_STATUS_GROUPS)
    )


def _latest_dated_proceedings_subquery(proceedings):
    """Return only the case key and status for rows on each case's max hearing date."""
    latest_dates = (
        select(
            proceedings.c.CaseId.label("case_id"),
            func.max(proceedings.c.DateOfHearing).label("latest_hearing_date"),
        )
        .group_by(proceedings.c.CaseId)
        .subquery("latest_hearing_dates")
    )
    return (
        select(
            proceedings.c.CaseId.label("case_id"),
            proceedings.c.CaseStatusId.label("proceeding_status_id"),
        )
        .select_from(
            proceedings.join(
                latest_dates,
                (proceedings.c.CaseId == latest_dates.c.case_id)
                & (proceedings.c.DateOfHearing == latest_dates.c.latest_hearing_date),
            )
        )
        .subquery("latest_proceedings")
    )


def _build_latest_proceeding_status_statement(cases, proceedings):
    """Count distinct cases by case status and latest dated proceeding status."""
    latest_proceedings = _latest_dated_proceedings_subquery(proceedings)
    return (
        select(
            cases.c.CaseStatusId.label("case_status_id"),
            latest_proceedings.c.proceeding_status_id.label(
                "latest_proceeding_status_id"
            ),
            func.count(func.distinct(cases.c.CaseId)).label("case_count"),
        )
        .select_from(
            cases.outerjoin(
                latest_proceedings,
                cases.c.CaseId == latest_proceedings.c.case_id,
            )
        )
        .group_by(
            cases.c.CaseStatusId,
            latest_proceedings.c.proceeding_status_id,
        )
        .order_by(
            cases.c.CaseStatusId,
            latest_proceedings.c.proceeding_status_id,
        )
        .limit(MAX_STATUS_GROUPS * MAX_STATUS_GROUPS)
    )


def _build_latest_proceeding_tie_statement(proceedings):
    """Count latest-date rows and distinct cases to expose maximum-date ties."""
    latest_proceedings = _latest_dated_proceedings_subquery(proceedings)
    return select(
        func.count().label("latest_rows"),
        func.count(func.distinct(latest_proceedings.c.case_id)).label(
            "distinct_cases"
        ),
    ).select_from(latest_proceedings)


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

            if "CaseStatusId" in tables["Cases"].c:
                print("\\nPending report candidate: excluding decision statuses 10 and 11")
                total, non_decision, decisions, null_status = connection.execute(
                    _build_pending_candidate_count_statement(tables["Cases"])
                ).one()
                print(f"  Total Cases: {int(total)}")
                print(f"  CaseStatusId NOT IN (10, 11): {int(non_decision)}")
                print(f"  CaseStatusId IN (10, 11): {int(decisions)}")
                print(f"  CaseStatusId IS NULL: {int(null_status)}")
                print(
                    "  Reconciliation (non-decision + decision + NULL): "
                    f"{int(non_decision + decisions + null_status)}"
                )


            required_parity_columns = {
                "CaseStatusId", "CaseId", "InstitutionDate", "AddedDatetime"
            }
            if (
                "CaseProceeding" in tables
                and required_parity_columns.issubset(tables["Cases"].c.keys())
                and {"CaseId", "DateOfHearing"}.issubset(
                    tables["CaseProceeding"].c.keys()
                )
            ):
                print("\\nPending report date parity candidates (2025-01-01 to 2026-01-01; aggregate counts only):")
                print("  Candidate Pending predicate: Cases.CaseStatusId NOT IN (10, 11)")
                print("  Entry Date candidate: Cases.AddedDatetime (not source-confirmed)")
                print("  Next Hearing candidates: any dated proceeding vs latest dated proceeding")
                parity = connection.execute(
                    _build_pending_date_parity_statement(
                        tables["Cases"],
                        tables["CaseProceeding"],
                        date(2025, 1, 1),
                        date(2026, 1, 1),
                    )
                ).one()
                labels = (
                    "Candidate baseline",
                    "Institution Date",
                    "Entry Date candidate",
                    "Any proceeding hearing date",
                    "Latest proceeding hearing date",
                    "Institution + Entry",
                    "All three (any hearing)",
                    "All three (latest hearing)",
                )
                for label, value in zip(labels, parity):
                    print(f"  {label}: {int(value)}")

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

            if "CaseProceeding" in tables and "CaseId" in tables["Cases"].c:
                cases = tables["Cases"]
                proceedings = tables["CaseProceeding"]
                case_required = {"CaseId", "CaseStatusId"}
                proceeding_required = {"CaseId", "CaseStatusId", "DateOfHearing"}
                if case_required.issubset(cases.c.keys()) and proceeding_required.issubset(proceedings.c.keys()):
                    print("\nDistinct cases by Cases status + ANY linked proceeding status:")
                    print("  Counts are distinct CaseId values; groups may overlap across proceeding statuses.")
                    rows = connection.execute(
                        _build_case_proceeding_status_statement(cases, proceedings)
                    ).all()
                    for case_status, proceeding_status, count in rows:
                        case_label = "(NULL)" if case_status is None else str(case_status)
                        proceeding_label = "(NO PROCEEDING)" if proceeding_status is None else str(proceeding_status)
                        print(f"  Cases={case_label}, Proceeding={proceeding_label}: {int(count)}")

                    print("\nDistinct cases by Cases status + LATEST dated proceeding status:")
                    rows = connection.execute(
                        _build_latest_proceeding_status_statement(cases, proceedings)
                    ).all()
                    for case_status, proceeding_status, count in rows:
                        case_label = "(NULL)" if case_status is None else str(case_status)
                        proceeding_label = "(NO DATED PROCEEDING)" if proceeding_status is None else str(proceeding_status)
                        print(f"  Cases={case_label}, LatestProceeding={proceeding_label}: {int(count)}")

                    latest_rows, distinct_latest_cases = connection.execute(
                        _build_latest_proceeding_tie_statement(proceedings)
                    ).one()
                    print("\nLatest-hearing tie diagnostic:")
                    print(f"  Latest-date proceeding rows: {int(latest_rows)}")
                    print(f"  Distinct cases with a dated proceeding: {int(distinct_latest_cases)}")
                    print(f"  Extra rows caused by same-date ties: {int(latest_rows - distinct_latest_cases)}")
                else:
                    print("\nProceeding comparison skipped: required columns are missing.")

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

            print("\\nDate range summaries (aggregate only; no individual records):")
            for table_name, column_names in DATE_CHECKS.items():
                table = tables.get(table_name)
                if table is None:
                    continue
                for column_name in column_names:
                    if column_name not in table.c:
                        continue
                    distinct_key = (
                        table.c.CaseId
                        if table_name == "CaseProceeding" and "CaseId" in table.c
                        else None
                    )
                    summary = connection.execute(
                        _build_date_range_summary_statement(
                            table, table.c[column_name], distinct_key
                        )
                    ).one()
                    total_rows, populated_rows, distinct_dates, minimum_date, maximum_date = summary[:5]
                    print(f"  {table_name}.{column_name}:")
                    print(f"    Rows: {int(total_rows)}; populated dates: {int(populated_rows)}; NULL: {int(total_rows - populated_rows)}")
                    print(f"    Distinct date values: {int(distinct_dates)}")
                    print(f"    Minimum date: {_safe_label(minimum_date) if minimum_date is not None else '(NONE)'}")
                    print(f"    Maximum date: {_safe_label(maximum_date) if maximum_date is not None else '(NONE)'}")
                    if distinct_key is not None:
                        print(f"    Distinct cases with a dated proceeding: {int(summary[5])}")
                        print("    Note: proceeding rows and distinct cases are separate counts.")

    except (SQLAlchemyError, ValueError, TypeError, KeyError) as error:
        print(
            "FAILED: Pending Cases metadata/aggregate inspection failed. "
            f"{type(error).__name__}: {error}"
        )
        return 1
    finally:
        engine.dispose()

    print("\nInspection complete.")
    print("Proceeding-status groups are diagnostic and may overlap across statuses.")
    print("Latest-hearing status uses MAX(DateOfHearing); same-date ties are reported.")
    print("Aggregates describe stored values only; they do NOT establish")
    print("the Pending Cases report predicate or date-boundary semantics.")
    print("No writes were attempted; the Oracle read-only transaction guard was enabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
