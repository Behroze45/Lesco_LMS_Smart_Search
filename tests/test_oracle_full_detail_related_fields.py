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



def test_oracle_consumer_full_detail_includes_all_reviewed_customer_profile_fields():
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    plan = SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Consumer Profile",
                base_entity="consumer",
                columns=[
                    FieldReference(entity="consumer", field="reference_number"),
                ],
            )
        ],
        explanation="Showing consumer profile.",
    )
    expanded = _apply_oracle_full_detail_columns(plan)
    selected = {
        column.field for column in expanded.result_tables[0].columns
    }
    expected = {
        name
        for name, field in ORACLE_SCHEMA_REGISTRY.get_entity("consumer").fields.items()
        if field.displayable
    }
    assert selected == expected


def test_archived_cases_screen_includes_verified_case_type_code_without_guessing_unresolved_fields():
    from app.search.service import _apply_oracle_archived_cases_screen

    plan = SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Archived Cases",
                base_entity="case",
                columns=[FieldReference(entity="case", field="case_number")],
            )
        ],
        explanation="Archived Cases screen.",
    )

    expanded = _apply_oracle_archived_cases_screen(plan)
    selected = {
        (column.entity, column.field)
        for column in expanded.result_tables[0].columns
    }

    assert ("case", "category") in selected
    assert ("case", "case_number") in selected
    assert ("case", "file_number") not in selected
    assert ("case", "added_by") not in selected
    assert ("subdivision_hierarchy", "region_name") not in selected
    assert not expanded.result_tables[0].filters
