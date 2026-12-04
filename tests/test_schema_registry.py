from app.schema_registry.registry import FieldDefinition, SCHEMA_REGISTRY
from app.search.validator import (
    ALLOWED_FIELDS,
    DISPLAYABLE_FIELDS,
    FILTERABLE_FIELDS,
    SORTABLE_FIELDS,
    entities_are_related,
    validate_field,
)


def test_registry_exposes_only_current_development_entities():
    assert set(SCHEMA_REGISTRY.entities) == {"case", "advocate", "consumer"}


def test_registry_fields_match_validator_allowlists():
    for entity, definition in SCHEMA_REGISTRY.entities.items():
        assert ALLOWED_FIELDS[entity] == set(definition.fields)
        assert DISPLAYABLE_FIELDS[entity] == {
            name for name, field in definition.fields.items() if field.displayable
        }
        assert FILTERABLE_FIELDS[entity] == {
            name for name, field in definition.fields.items() if field.filterable
        }
        assert SORTABLE_FIELDS[entity] == {
            name for name, field in definition.fields.items() if field.sortable
        }


def test_registry_preserves_only_known_case_advocate_relationship():
    assert entities_are_related("case", "advocate")
    assert not entities_are_related("case", "consumer")
    assert not entities_are_related("advocate", "consumer")


def test_unknown_fields_are_rejected_by_registry():
    try:
        SCHEMA_REGISTRY.get_field("case", "password")
    except ValueError as error:
        assert "Unknown LMS field" in str(error)
    else:
        raise AssertionError("Unknown field was accepted")


def test_filter_and_sort_permissions_are_schema_driven():
    validate_field("advocate", "name", "filter")
    validate_field("advocate", "name", "sort")
    try:
        validate_field("advocate", "contact", "sort")
    except ValueError:
        pass
    else:
        raise AssertionError("Non-sortable field was accepted")


def test_only_explicit_user_facing_fields_are_displayable():
    expected = {
        "case": {
            "case_number", "title", "category", "status", "court_name",
            "filing_date", "next_hearing",
        },
        "advocate": {"name", "enrollment_number", "contact"},
        "consumer": {
            "reference_number", "consumer_name", "billing_status",
            "outstanding_amount", "meter_reading",
        },
    }

    assert DISPLAYABLE_FIELDS == expected


def test_internal_primary_and_foreign_keys_are_not_displayable():
    for entity in SCHEMA_REGISTRY.entities:
        try:
            validate_field(entity, "id", "display")
        except ValueError as error:
            assert "not allowed for display" in str(error)
        else:
            raise AssertionError(f"{entity}.id must not be displayable")

    try:
        validate_field("case", "advocate_id", "display")
    except ValueError as error:
        assert "not allowed for display" in str(error)
    else:
        raise AssertionError("case.advocate_id must not be displayable")


def test_display_permissions_are_independent_from_filter_and_sort_permissions():
    validate_field("advocate", "contact", "display")
    validate_field("advocate", "contact", "filter")
    try:
        validate_field("advocate", "contact", "sort")
    except ValueError:
        pass
    else:
        raise AssertionError("Non-sortable contact field was accepted")


def test_field_permissions_default_to_deny():
    field = FieldDefinition(
        name="internal_value",
        label="Internal Value",
        data_type="text",
    )

    assert not field.displayable
    assert not field.filterable
    assert not field.sortable
