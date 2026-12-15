from sqlalchemy import Column, MetaData, String, Table
from sqlalchemy.dialects import oracle

from scripts.inspect_oracle_pending_case_metadata import (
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
