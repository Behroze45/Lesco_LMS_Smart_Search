from app.data_access.oracle_adapter import (
    OracleFieldReference,
    OracleFilter,
    OracleReadOnlyDataAccess,
    OracleSort,
)
from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY


def _adapter():
    adapter = object.__new__(OracleReadOnlyDataAccess)
    adapter._registry = ORACLE_SCHEMA_REGISTRY
    return adapter
from app.search.schemas import (
    FieldReference,
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
    SortCondition,
)


def test_case_advocate_search_plan_preserves_cross_entity_fields_filters_and_sorting():
    adapter = _adapter()
    captured = []

    def capture(request):
        captured.append(request)
        return []

    adapter.execute_search = capture
    plan = SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Cases and advocates",
                base_entity="case",
                columns=[
                    FieldReference(entity="case", field="case_number"),
                    FieldReference(entity="advocate", field="name"),
                    FieldReference(entity="advocate", field="enrollment_number"),
                ],
                filters=[
                    FilterCondition(
                        entity="case",
                        field="status",
                        operator="equals",
                        value=1,
                    ),
                    FilterCondition(
                        entity="advocate",
                        field="name",
                        operator="contains",
                        value="Ali",
                    ),
                ],
                sort_by=[
                    SortCondition(
                        entity="advocate",
                        field="name",
                        direction="asc",
                    )
                ],
                limit=25,
            )
        ],
        explanation="Cases with their assigned advocates.",
    )

    adapter.execute_search_plan(plan)

    assert len(captured) == 1
    request = captured[0]
    assert request.entity == "case"
    assert request.columns == (
        OracleFieldReference("case", "case_number"),
        OracleFieldReference("advocate", "name"),
        OracleFieldReference("advocate", "enrollment_number"),
    )
    assert request.filters == (
        OracleFilter("status", "equals", 1),
        OracleFilter("name", "contains", "Ali", entity="advocate"),
    )
    assert request.sort_by == (OracleSort("name", "asc", entity="advocate"),)
    assert request.limit == 25


def test_case_proceedings_search_plan_preserves_parent_and_child_fields_and_filters():
    adapter = _adapter()
    captured = []

    def capture(request):
        captured.append(request)
        return []

    adapter.execute_search = capture
    plan = SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Cases and proceedings",
                base_entity="case",
                columns=[
                    FieldReference(entity="case", field="case_number"),
                    FieldReference(entity="case_proceeding", field="hearing_date"),
                ],
                filters=[
                    FilterCondition(
                        entity="case",
                        field="case_number",
                        operator="contains",
                        value="W.P.",
                    ),
                    FilterCondition(
                        entity="case_proceeding",
                        field="hearing_date",
                        operator="greater_or_equal",
                        value="2026-01-01",
                    ),
                ],
                sort_by=[
                    SortCondition(
                        entity="case_proceeding",
                        field="hearing_date",
                        direction="desc",
                    )
                ],
                limit=20,
            )
        ],
        explanation="Cases with their proceedings.",
    )

    adapter.execute_search_plan(plan)

    assert len(captured) == 1
    request = captured[0]
    assert request.entity == "case"
    assert request.columns == (
        OracleFieldReference("case", "case_number"),
        OracleFieldReference("case_proceeding", "hearing_date"),
    )
    assert request.filters == (
        OracleFilter("case_number", "contains", "W.P."),
        OracleFilter(
            "hearing_date",
            "greater_or_equal",
            "2026-01-01",
            entity="case_proceeding",
        ),
    )
    assert request.sort_by == (
        OracleSort("hearing_date", "desc", entity="case_proceeding"),
    )
    assert request.limit == 20
