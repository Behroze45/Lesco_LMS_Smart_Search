from datetime import date
from unittest.mock import patch

from app.search.schemas import (
    FieldReference,
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
)
from app.search.service import (
    _apply_oracle_archived_cases_screen,
    _apply_oracle_decided_cases_screen,
    _apply_oracle_initiated_cases_screen,
    _apply_oracle_pending_cases_screen,
    _apply_oracle_unattended_cases_screen,
    _apply_oracle_up_to_1_lac_screen,
)


def _case_plan(*, filters=(), any_of=()):
    return SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Case report",
                base_entity="case",
                columns=[FieldReference(entity="case", field="case_number")],
                filters=list(filters),
                any_of=list(any_of),
            )
        ],
        explanation="Report filter override regression.",
    )


def _conditions(items):
    return {
        (
            item.entity,
            item.field,
            item.operator,
            tuple(item.value) if isinstance(item.value, list) else item.value,
        )
        for item in items
    }


def test_archived_report_replaces_planner_conditions_on_all_rule_fields():
    controlled = [
        FilterCondition(entity="case", field="case_status_id", operator="equals", value=1),
        FilterCondition(entity="case", field="advocate_id", operator="is_not_null"),
        FilterCondition(entity="case", field="filing_date", operator="greater_than", value="2026-01-01"),
        FilterCondition(entity="case", field="added_datetime", operator="greater_than", value="2026-01-01"),
    ]
    unrelated = FilterCondition(
        entity="case", field="plaintiff", operator="contains", value="Ali"
    )
    with patch(
        "app.search.service._three_months_before",
        return_value=date(2026, 9, 30),
    ):
        table = _apply_oracle_archived_cases_screen(
            _case_plan(filters=[*controlled, unrelated], any_of=controlled)
        ).result_tables[0]

    assert _conditions(table.filters) == {
        ("case", "case_status_id", "equals", 12),
        ("case", "advocate_id", "is_null", None),
        ("case", "filing_date", "less_than", "2026-10-01"),
        ("case", "added_datetime", "less_than", "2026-10-01"),
        ("case", "plaintiff", "contains", "Ali"),
    }
    assert table.any_of == []


def test_pending_report_replaces_status_conditions_in_and_and_or_groups():
    planner_status = [
        FilterCondition(entity="case", field="case_status_id", operator="equals", value=13),
        FilterCondition(entity="case_status", field="case_status_name", operator="equals", value="Pending"),
    ]
    unrelated = FilterCondition(
        entity="case", field="plaintiff", operator="contains", value="Ali"
    )
    table = _apply_oracle_pending_cases_screen(
        _case_plan(filters=[*planner_status, unrelated], any_of=planner_status + [unrelated])
    ).result_tables[0]

    assert _conditions(table.filters) == {
        ("case", "case_status_id", "not_equals", 10),
        ("case", "case_status_id", "not_equals", 11),
        ("case", "plaintiff", "contains", "Ali"),
    }
    assert table.any_of == [unrelated]


def test_initiated_report_replaces_status_and_advocate_conditions():
    controlled = [
        FilterCondition(entity="case", field="case_status_id", operator="not_equals", value=12),
        FilterCondition(entity="case", field="advocate_id", operator="is_not_null"),
    ]
    unrelated = FilterCondition(
        entity="case", field="plaintiff", operator="contains", value="Ali"
    )
    table = _apply_oracle_initiated_cases_screen(
        _case_plan(filters=[*controlled, unrelated], any_of=controlled + [unrelated])
    ).result_tables[0]

    assert _conditions(table.filters) == {
        ("case", "case_status_id", "equals", 12),
        ("case", "advocate_id", "is_null", None),
        ("case", "plaintiff", "contains", "Ali"),
    }
    assert table.any_of == [unrelated]


def test_unattended_report_replaces_status_and_advocate_conditions():
    controlled = [
        FilterCondition(entity="case", field="case_status_id", operator="equals", value=10),
        FilterCondition(entity="case", field="advocate_id", operator="is_null"),
    ]
    unrelated = FilterCondition(
        entity="case", field="plaintiff", operator="contains", value="Ali"
    )
    table = _apply_oracle_unattended_cases_screen(
        _case_plan(filters=[*controlled, unrelated], any_of=controlled + [unrelated])
    ).result_tables[0]

    assert _conditions(table.filters) == {
        ("case", "case_status_id", "not_equals", 10),
        ("case", "case_status_id", "not_equals", 11),
        ("case", "case_status_id", "not_equals", 14),
        ("case", "case_status_id", "not_equals", 18),
        ("case", "advocate_id", "is_not_null", None),
        ("case", "plaintiff", "contains", "Ali"),
    }
    assert table.any_of == [unrelated]


def test_decided_report_replaces_planner_status_conditions():
    controlled = FilterCondition(
        entity="case", field="case_status_id", operator="equals", value=13
    )
    unrelated = FilterCondition(
        entity="case", field="plaintiff", operator="contains", value="Ali"
    )
    table = _apply_oracle_decided_cases_screen(
        _case_plan(filters=[controlled, unrelated], any_of=[controlled, unrelated])
    ).result_tables[0]

    assert _conditions(table.filters) == {
        ("case", "case_status_id", "in", (10, 11, 18)),
        ("case", "plaintiff", "contains", "Ali"),
    }
    assert table.any_of == [unrelated]


def test_up_to_one_lac_replaces_planner_disputed_amount_conditions():
    controlled = [
        FilterCondition(entity="case_proceeding", field="disputed_amount", operator="greater_than", value=500000),
        FilterCondition(entity="case_proceeding", field="disputed_amount", operator="less_than", value=200000),
    ]
    unrelated = FilterCondition(
        entity="case", field="plaintiff", operator="contains", value="Ali"
    )
    table = _apply_oracle_up_to_1_lac_screen(
        _case_plan(filters=[*controlled, unrelated], any_of=controlled + [unrelated])
    ).result_tables[0]

    assert _conditions(table.filters) == {
        ("case_proceeding", "disputed_amount", "greater_than", 0),
        ("case_proceeding", "disputed_amount", "less_or_equal", 100000),
        ("case", "plaintiff", "contains", "Ali"),
    }
    assert table.any_of == [unrelated]
