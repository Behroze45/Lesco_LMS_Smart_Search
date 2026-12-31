"""Oracle-backed schema registry projection.

All reviewed relationship evidence is retained for planning and diagnostics.
Only explicitly approved relationships are traversable as join paths.
"""

from types import MappingProxyType

from app.database.oracle_lms_schema import (
    ORACLE_ENTITIES,
    ORACLE_RELATIONSHIPS,
    ORACLE_SEARCHABLE_ENTITIES,
 )
from app.schema_registry.registry import (
    EntityDefinition,
    FieldDefinition,
    RelationshipDefinition,
    SchemaRegistry,
)


def build_oracle_schema_registry() -> SchemaRegistry:
    """Build a fail-closed logical registry from reviewed Oracle mappings."""
    entities: dict[str, EntityDefinition] = {}

    for entity_name, mapping in ORACLE_ENTITIES.items():
        fields = {
            logical_name: FieldDefinition(
                name=logical_name,
                label=field.label,
                data_type=field.data_type,
                displayable=field.displayable,
                filterable=field.filterable,
                sortable=field.sortable,
                physical_column=field.column,
                virtual=field.virtual,
            )
            for logical_name, field in mapping.fields.items()
        }
        entities[entity_name] = EntityDefinition(
            name=entity_name,
            fields=MappingProxyType(fields),
            physical_table=mapping.table,
            key_columns=mapping.key_columns,
            key_review=mapping.key_review,
        )

    # Virtual fields from the verified CIBS Reconcile Cases aggregate.
    # Filter/sort only: resolved by the dedicated report SQL, not Cases columns.
    cibs_fields = {
        "cibs_customer_id": ("CIBS Customer ID", "numeric"),
        "cibs_reference_no": ("CIBS Reference No", "text"),
        "cibs_customer_name": ("CIBS Consumer Name", "text"),
        "cibs_address": ("CIBS Consumer Address", "text"),
        "cibs_circle": ("CIBS Circle", "text"),
        "cibs_division": ("CIBS Division", "text"),
        "cibs_sub_division": ("CIBS Sub Division", "text"),
        "cibs_subdiv_code": ("CIBS Sub Division Code", "text"),
        "cibs_orders": ("CIBS Orders", "numeric"),
        "cibs_court_orders": ("CIBS Court Orders", "numeric"),
        "cibs_first_deferral_date": ("CIBS First Deferral Date", "date"),
        "cibs_last_deferral_date": ("CIBS Last Deferral Date", "date"),
        "cibs_deferred_amount": ("CIBS Deferred Amount", "numeric"),
        "cibs_released_amount": ("CIBS Released Amount", "numeric"),
        "cibs_released_consumer": ("CIBS Released in Consumer Favour", "numeric"),
        "cibs_outstanding_deferred": ("CIBS Outstanding Deferred", "numeric"),
        "cibs_last_authority_type": ("CIBS Last Authority Type", "numeric"),
        "cibs_last_authority_subtype": ("CIBS Last Authority Subtype", "numeric"),
        "cibs_last_authority": ("CIBS Last Authority", "text"),
        "cibs_last_authority_name": ("CIBS Last Authority Name", "text"),
        "cibs_last_ro_name": ("CIBS Last RO Name", "text"),
        "cibs_last_authority_type_name": ("CIBS Last Authority Type Name", "text"),
    }
    case_entity = entities.get("case")
    if case_entity is not None:
        case_fields = dict(case_entity.fields)
        for field_name, (label, data_type) in cibs_fields.items():
            case_fields[field_name] = FieldDefinition(
                name=field_name, label=label, data_type=data_type,
                displayable=False, filterable=True, sortable=True, virtual=True,
            )
        entities["case"] = EntityDefinition(
            name="case", fields=MappingProxyType(case_fields),
            physical_table=case_entity.physical_table,
            key_columns=case_entity.key_columns, key_review=case_entity.key_review,
        )

    relationship_definitions = {
        item.name: RelationshipDefinition(
            name=item.name,
            left_entity=item.left_entity,
            left_column=item.left_column,
            right_entity=item.right_entity,
            right_column=item.right_column,
            cardinality=item.cardinality,
            join_type=item.join_type,
            evidence=item.evidence,
            approved=item.production_ready,
            right_column_cast=item.right_column_cast,
        )
        for item in ORACLE_RELATIONSHIPS
    }
    relationships = {
        frozenset({item.left_entity, item.right_entity})
        for item in relationship_definitions.values()
        if item.approved
    }
    return SchemaRegistry(
        entities=entities,
        relationships=relationships,
        relationship_definitions=relationship_definitions,
    )


def is_oracle_search_result_base(entity: str, title: str) -> bool:
    """Return whether an entity is an original LMS search/report row source."""
    return entity in ORACLE_SEARCHABLE_ENTITIES or (
        entity == "advocate_payment"
        and title.casefold() == "monthly payments due"
    )


# Active Oracle business-data registry; joins remain disabled by default.
ORACLE_SCHEMA_REGISTRY = build_oracle_schema_registry()


__all__ = [
    "ORACLE_SCHEMA_REGISTRY",
    "ORACLE_SEARCHABLE_ENTITIES",
    "build_oracle_schema_registry",
    "is_oracle_search_result_base",
]
