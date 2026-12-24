from app.schema_registry.registry import SCHEMA_REGISTRY, FieldDefinition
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


def test_relationship_metadata_requires_explicit_approval_for_join_paths():
    from app.schema_registry.registry import (
        EntityDefinition,
        RelationshipDefinition,
        SchemaRegistry,
    )

    entities = {
        name: EntityDefinition(name=name, fields={})
        for name in ("case", "advocate", "office")
    }
    relationship = RelationshipDefinition(
        name="case_advocate",
        left_entity="case",
        left_column="AdvocateId",
        right_entity="advocate",
        right_column="AdvocateId",
        cardinality="many_to_one",
        join_type="left_outer",
        evidence="Live key and match-rate validation.",
        approved=False,
    )
    registry = SchemaRegistry(
        entities=entities,
        relationships=set(),
        relationship_definitions={"case_advocate": relationship},
    )

    assert registry.get_relationship("case_advocate").left_column == "AdvocateId"
    assert not registry.are_related("case", "advocate")
    try:
        registry.get_join_path("case", "advocate")
    except ValueError as error:
        assert "No approved join path" in str(error)
    else:
        raise AssertionError("Unapproved relationship was traversed")


def test_join_path_uses_only_approved_relationships_and_finds_shortest_path():
    from app.schema_registry.registry import (
        EntityDefinition,
        RelationshipDefinition,
        SchemaRegistry,
    )

    entities = {
        name: EntityDefinition(name=name, fields={})
        for name in ("case", "advocate", "office")
    }
    relationships = {
        "case_advocate": RelationshipDefinition(
            name="case_advocate",
            left_entity="case",
            left_column="AdvocateId",
            right_entity="advocate",
            right_column="AdvocateId",
            cardinality="many_to_one",
            join_type="left_outer",
            evidence="validated",
            approved=True,
        ),
        "advocate_office": RelationshipDefinition(
            name="advocate_office",
            left_entity="advocate",
            left_column="OfficeId",
            right_entity="office",
            right_column="OfficeId",
            cardinality="many_to_one",
            join_type="left_outer",
            evidence="not approved",
            approved=False,
        ),
    }
    registry = SchemaRegistry(
        entities=entities,
        relationships={frozenset({"case", "advocate"})},
        relationship_definitions=relationships,
    )

    path = registry.get_join_path("case", "advocate")
    assert [item.name for item in path] == ["case_advocate"]
    try:
        registry.get_join_path("case", "office")
    except ValueError as error:
        assert "No approved join path" in str(error)
    else:
        raise AssertionError("Path through an unapproved edge was accepted")


def test_oracle_registry_blocks_unapproved_case_to_proceeding_status_multi_hop():
    from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY

    assert not ORACLE_SCHEMA_REGISTRY.are_related("case", "proceeding_case_status")
    try:
        ORACLE_SCHEMA_REGISTRY.get_join_path("case", "proceeding_case_status")
    except ValueError as error:
        assert "No approved join path" in str(error)
    else:
        raise AssertionError("Unallowlisted multi-hop status path was accepted")
    assert not ORACLE_SCHEMA_REGISTRY.are_related("advocate", "office")
    # A LEFT OUTER relationship preserves its declared left/base entity.
    assert ORACLE_SCHEMA_REGISTRY.are_related("case", "advocate")
    assert not ORACLE_SCHEMA_REGISTRY.are_related("advocate", "case")
    assert ORACLE_SCHEMA_REGISTRY.are_related("direction_case_action", "direction_case")
    assert not ORACLE_SCHEMA_REGISTRY.are_related("direction_case", "direction_case_action")
    assert ORACLE_SCHEMA_REGISTRY.are_related("case_proceeding", "case")
