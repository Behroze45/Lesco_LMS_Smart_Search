from datetime import date

from sqlalchemy import Column, Date, MetaData, String, Table
from sqlalchemy.dialects import oracle

from scripts.inspect_oracle_pending_case_metadata import (
    _build_case_status_lookup_statement,
    _build_date_completeness_statement,
    _build_pending_date_parity_statement,
    _build_status_statement,
    _safe_label,
)


def test_status_aggregate_uses_oracle_safe_count_alias():
    metadata = MetaData()
    table = Table(
        "Cases",
        metadata,
        Column("Status", String(50)),
        schema="LMS",
    )

    sql = str(
        _build_status_statement(table.c.Status, table).compile(
            dialect=oracle.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )

    assert "AS row_count" in sql
    assert "AS rows" not in sql
    assert "FETCH FIRST 50 ROWS ONLY" in sql


def test_safe_label_removes_line_breaks_and_limits_length():
    assert _safe_label("Pending\nCase\rStatus") == "Pending Case Status"
    assert len(_safe_label("x" * 100)) == 80



def test_pending_candidate_counts_split_non_decision_decision_and_null_statuses():
    from scripts.inspect_oracle_pending_case_metadata import (
        _build_pending_candidate_count_statement,
    )

    metadata = MetaData()
    cases = Table(
        "Cases",
        metadata,
        Column("CaseStatusId", String(10)),
        schema="LMS",
    )
    sql = str(
        _build_pending_candidate_count_statement(cases).compile(
            dialect=oracle.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    ).lower()

    assert "count(*)" in sql
    assert "not in (10, 11)" in sql
    assert "in (10, 11)" in sql
    assert "is null" in sql
    assert "as non_decision_cases" in sql
    assert "as decision_cases" in sql
    assert "as null_status_cases" in sql

def test_case_status_lookup_uses_left_outer_join_and_aggregate():
    metadata = MetaData()
    cases = Table(
        "Cases",
        metadata,
        Column("CaseStatusId", String(10)),
        schema="LMS",
    )
    statuses = Table(
        "CaseStatus",
        metadata,
        Column("CaseStatusId", String(10)),
        Column("CaseStatusName", String(80)),
        schema="LMS",
    )

    sql = str(
        _build_case_status_lookup_statement(cases, statuses).compile(
            dialect=oracle.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )

    assert "LEFT OUTER JOIN" in sql
    assert "GROUP BY" in sql
    assert "count(*)" in sql.lower()


def test_date_completeness_statement_counts_rows_and_non_null_dates():
    metadata = MetaData()
    table = Table(
        "Cases",
        metadata,
        Column("InstitutionDate", String(20)),
        schema="LMS",
    )

    sql = str(
        _build_date_completeness_statement(
            table,
            table.c.InstitutionDate,
        ).compile(
            dialect=oracle.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )

    assert "count(*)" in sql.lower()
    assert 'count("LMS"."Cases"."InstitutionDate")' in sql


def test_case_proceeding_status_statement_uses_outer_join_and_distinct_cases():
    from scripts.inspect_oracle_pending_case_metadata import (
        _build_case_proceeding_status_statement,
    )

    metadata = MetaData()
    cases = Table(
        "Cases", metadata,
        Column("CaseId", String(20)),
        Column("CaseStatusId", String(10)),
        schema="LMS",
    )
    proceedings = Table(
        "CaseProceeding", metadata,
        Column("CaseId", String(20)),
        Column("CaseStatusId", String(10)),
        schema="LMS",
    )
    sql = str(
        _build_case_proceeding_status_statement(cases, proceedings).compile(
            dialect=oracle.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    assert "LEFT OUTER JOIN" in sql
    assert "count(distinct" in sql.lower()
    assert "GROUP BY" in sql


def test_latest_proceeding_statement_uses_max_date_and_distinct_cases():
    from scripts.inspect_oracle_pending_case_metadata import (
        _build_latest_proceeding_status_statement,
    )

    metadata = MetaData()
    cases = Table(
        "Cases", metadata,
        Column("CaseId", String(20)),
        Column("CaseStatusId", String(10)),
        schema="LMS",
    )
    proceedings = Table(
        "CaseProceeding", metadata,
        Column("CaseId", String(20)),
        Column("CaseStatusId", String(10)),
        Column("DateOfHearing", String(20)),
        schema="LMS",
    )
    sql = str(
        _build_latest_proceeding_status_statement(cases, proceedings).compile(
            dialect=oracle.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    )
    sql_lower = sql.lower()
    assert "max(" in sql_lower
    assert "left outer join" in sql_lower
    assert "count(distinct" in sql_lower
    assert "latest_hearing_dates" in sql_lower

def test_date_range_summary_counts_range_and_distinct_entities():
    from scripts.inspect_oracle_pending_case_metadata import (
        _build_date_range_summary_statement,
    )

    metadata = MetaData()
    proceedings = Table(
        "CaseProceeding",
        metadata,
        Column("CaseId", String(20)),
        Column("DateOfHearing", String(20)),
        schema="LMS",
    )
    sql = str(
        _build_date_range_summary_statement(
            proceedings,
            proceedings.c.DateOfHearing,
            proceedings.c.CaseId,
        ).compile(
            dialect=oracle.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    ).lower()

    assert "count(*)" in sql
    assert "count(" in sql and "distinct" in sql
    assert "min(" in sql
    assert "max(" in sql
    assert "distinct_entities" in sql




def test_pending_date_parity_compares_entry_and_any_vs_latest_hearing_candidates():
    metadata = MetaData()
    cases = Table(
        "Cases",
        metadata,
        Column("CaseId", String(20)),
        Column("CaseStatusId", String(10)),
        Column("InstitutionDate", Date),
        Column("AddedDatetime", Date),
        schema="LMS",
    )
    proceedings = Table(
        "CaseProceeding",
        metadata,
        Column("CaseId", String(20)),
        Column("DateOfHearing", Date),
        schema="LMS",
    )

    statement = _build_pending_date_parity_statement(
        cases, proceedings, date(2025, 1, 1), date(2026, 1, 1)
    )
    sql = str(
        statement.compile(
            dialect=oracle.dialect(),
            compile_kwargs={"literal_binds": True},
        )
    ).lower()

    assert "not in (10, 11)" in sql
    assert '"institutiondate"' in sql
    assert '"addeddatetime"' in sql
    assert "exists (select 1" in sql
    assert "max(" in sql
    assert "candidate_baseline" in sql
    assert "entry_date_candidate" in sql
    assert "any_hearing_date" in sql
    assert "latest_hearing_date" in sql
    assert "institution_and_entry" in sql
    assert "all_three_any_hearing" in sql
    assert "all_three_latest_hearing" in sql
    assert "2025-01-01" in sql
    assert "2026-01-01" in sql
