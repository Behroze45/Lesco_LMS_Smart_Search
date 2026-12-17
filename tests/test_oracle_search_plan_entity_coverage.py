from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY
from app.search.schemas import FieldReference, ResultTablePlan, SearchPlan


def test_every_reviewed_oracle_entity_is_representable_in_a_search_plan():
    """Keep the planner's Pydantic entity contract aligned with the Oracle registry."""
    tables = []
    for entity_name, definition in ORACLE_SCHEMA_REGISTRY.entities.items():
        displayable_field = next(
            name
            for name, field in definition.fields.items()
            if field.displayable
        )
        tables.append(
            ResultTablePlan(
                title=f"{entity_name} records",
                base_entity=entity_name,
                columns=[
                    FieldReference(
                        entity=entity_name,
                        field=displayable_field,
                    )
                ],
            )
        )

    plan = SearchPlan(
        result_tables=tables[:5],
        explanation="Validate Oracle entity plan compatibility.",
    )
    assert len(plan.result_tables) == 5


def test_recently_integrated_oracle_entities_are_valid_plan_entities():
    expected = {
        "party_office",
        "party_office_instruction",
        "multi_office_case",
        "case_attachment",
        "document",
        "document_record",
        "legacy_document",
        "counsel_engagement",
        "case_approval",
        "decision",
        "case_status",
        "nature_of_case",
        "nature_of_dispute",
    }
    for entity_name in expected:
        definition = ORACLE_SCHEMA_REGISTRY.get_entity(entity_name)
        field_name = next(
            name
            for name, field in definition.fields.items()
            if field.displayable
        )
        plan = ResultTablePlan(
            title=f"{entity_name} records",
            base_entity=entity_name,
            columns=[
                FieldReference(entity=entity_name, field=field_name)
            ],
        )
        assert plan.base_entity == entity_name
