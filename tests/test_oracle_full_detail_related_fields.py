from app.search.schemas import FieldReference, ResultTablePlan, SearchPlan
from app.search.service import _apply_oracle_full_detail_columns


def test_oracle_case_full_detail_keeps_requested_advocate_fields():
    plan = SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Case and advocate details",
                base_entity="case",
                columns=[
                    FieldReference(entity="case", field="case_number"),
                    FieldReference(entity="advocate", field="name"),
                ],
            )
        ],
        explanation="Showing case and advocate details.",
    )

    expanded = _apply_oracle_full_detail_columns(plan)
    selected = {
        (column.entity, column.field)
        for column in expanded.result_tables[0].columns
    }

    assert ("advocate", "name") in selected
    assert ("case", "case_number") in selected
    assert sum(entity == "case" for entity, _ in selected) > 1
