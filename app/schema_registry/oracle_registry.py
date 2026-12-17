"""Oracle-backed schema registry projection.

All reviewed relationship evidence is retained for planning and diagnostics.
Only explicitly approved relationships are traversable as join paths.
"""

from types import MappingProxyType

from app.database.oracle_lms_schema import ORACLE_ENTITIES, ORACLE_RELATIONSHIPS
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


# Active Oracle business-data registry; joins remain disabled by default.
ORACLE_SCHEMA_REGISTRY = build_oracle_schema_registry()


__all__ = ["ORACLE_SCHEMA_REGISTRY", "build_oracle_schema_registry"]
