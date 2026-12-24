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

    assert ("case", "category_label") in selected
    assert ("case", "case_type") in selected
    assert ("proceeding_case_status", "case_status_name") in selected
    assert ("proceeding_case_status", "case_status_name") in selected
    assert ("case", "case_number") in selected
    assert ("case", "file_number") in selected
    assert ("case", "entered_by_user_id") not in selected
    assert ("lms_user", "user_name") in selected
    assert ("case", "court_name") in selected
    assert ("case", "party_office_name") in selected
    assert ("case", "court_id") not in selected
    assert ("case", "party_office_id") not in selected
    assert ("subdivision_hierarchy", "region_name") not in selected
    assert not expanded.result_tables[0].filters

    # These are the UI's actual searchable/filterable field mappings. The
    # unresolved lookup names are blank placeholders; their IDs stay hidden.
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    case = ORACLE_SCHEMA_REGISTRY.get_entity("case")
    for field in (
        "case_number",
        "title",
        "plaintiff",
        "defendant",
        "fir_number",
        "fir_date",
        "police_station",
        "computer_number",
        "computer_date",
        "filing_date",
        "reference_number",
        "file_number",
        "judge_name",
        "entry_number",
        "diary_number",
        "diary_date",
        "printing_date",
        "remarks",
        "category",
        "case_type",
        "nature_of_case_id",
        "nature_of_dispute_id",
        "case_status_id",
        "entered_by_user_id",
    ):
        if field == "case_type":
            assert not case.fields[field].filterable
        else:
            assert case.fields[field].filterable

    advocate = ORACLE_SCHEMA_REGISTRY.get_entity("advocate")
    assert advocate.fields["advocate_type"].filterable
    assert advocate.fields["name"].filterable
    status = ORACLE_SCHEMA_REGISTRY.get_entity("case_status")
    assert status.fields["case_status_name"].filterable
    nature = ORACLE_SCHEMA_REGISTRY.get_entity("nature_of_case")
    assert nature.fields["nature_of_case_name"].filterable
    dispute = ORACLE_SCHEMA_REGISTRY.get_entity("nature_of_dispute")
    assert dispute.fields["nature_of_dispute_name"].filterable
    hierarchy = ORACLE_SCHEMA_REGISTRY.get_entity("subdivision_hierarchy")
    for field in ("circle_name", "division_name", "subdivision_name"):
        assert hierarchy.fields[field].filterable
    proceeding = ORACLE_SCHEMA_REGISTRY.get_entity("case_proceeding")
    assert proceeding.fields["hearing_date"].filterable

def test_up_to_1_lac_screen_includes_verified_original_detail_grid_fields_only():
    from app.search.service import _apply_oracle_up_to_1_lac_screen

    plan = SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Cases up to 1 Lac",
                base_entity="case",
                columns=[
                    FieldReference(entity="case", field="case_number"),
                ],
            )
        ],
        explanation="Cases up to 1 Lac.",
    )

    expanded = _apply_oracle_up_to_1_lac_screen(plan)
    table = expanded.result_tables[0]
    selected = {(column.entity, column.field) for column in table.columns}

    assert selected == {
        ("case", "case_number"),
        ("case", "title"),
        ("case", "filing_date"),
        ("case", "reference_number"),
        ("case_status", "case_status_name"),
        ("advocate", "name"),
        ("case_proceeding", "hearing_date"),
        ("case_proceeding", "disputed_amount"),
        ("subdivision_hierarchy", "circle_name"),
        ("subdivision_hierarchy", "division_name"),
        ("subdivision_hierarchy", "subdivision_name"),
    }
    filters = {
        (item.entity, item.field, item.operator, item.value)
        for item in table.filters
    }
    assert (
        "case_proceeding",
        "disputed_amount",
        "greater_than",
        0,
    ) in filters
    assert (
        "case_proceeding",
        "disputed_amount",
        "less_or_equal",
        100000,
    ) in filters
    assert not any(
        item.entity in {"case", "case_status"}
        and item.field in {"status", "case_status_id", "case_status_name"}
        for item in table.filters
    )
