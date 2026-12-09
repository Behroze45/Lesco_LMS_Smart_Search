"""Oracle-backed schema registry projection.

This is intentionally separate from the development SQLite registry. It
projects only the reviewed Oracle manifest; it does not activate Oracle
execution. Relationships enter the registry only after an explicit
production_ready review decision.
"""

from types import MappingProxyType

from app.database.oracle_lms_schema import ORACLE_ENTITIES, ORACLE_RELATIONSHIPS
from app.schema_registry.registry import (
    EntityDefinition,
    FieldDefinition,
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

    relationships = {
        frozenset({item.left_entity, item.right_entity})
        for item in ORACLE_RELATIONSHIPS
        if item.production_ready
    }
    return SchemaRegistry(entities=entities, relationships=relationships)


# This registry is metadata only. The runtime continues to use the
# development registry until an Oracle query adapter is implemented.
ORACLE_SCHEMA_REGISTRY = build_oracle_schema_registry()


__all__ = ["ORACLE_SCHEMA_REGISTRY", "build_oracle_schema_registry"]
