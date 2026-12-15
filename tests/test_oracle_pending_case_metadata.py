from sqlalchemy import Column, MetaData, String, Table
from sqlalchemy.dialects import oracle

from scripts.inspect_oracle_pending_case_metadata import (
    _build_case_status_lookup_statement,
    _build_date_completeness_statement,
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
