from app.schema_registry.registry import SCHEMA_REGISTRY
from app.search.validator import (
    ALLOWED_FIELDS,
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
