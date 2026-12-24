"""Technology-independent metadata for entities exposed to Smart Search.

These definitions describe the local development schema only. Production LMS
metadata must be reviewed against the approved LMS API or Oracle schema.
"""

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class FieldDefinition:
    name: str
    label: str
    data_type: str
    displayable: bool = False
    filterable: bool = False
    sortable: bool = False
    physical_column: str | None = None
    virtual: bool = False


@dataclass(frozen=True, slots=True)
class EntityDefinition:
    name: str
    fields: Mapping[str, FieldDefinition]
    physical_table: str | None = None
    key_columns: tuple[str, ...] = ()
    key_review: str | None = None


@dataclass(frozen=True, slots=True)
class RelationshipDefinition:
    """Reviewed relationship metadata; approval is independent of evidence."""

    name: str
    left_entity: str
    left_column: str
    right_entity: str
    right_column: str
    cardinality: str
    join_type: str
    evidence: str
    approved: bool = False
    right_column_cast: str | None = None

    def connects(self, first: str, second: str) -> bool:
        return {first, second} == {self.left_entity, self.right_entity}


class SchemaRegistry:
    def __init__(
        self,
        entities: Mapping[str, EntityDefinition],
        relationships: set[frozenset[str]],
        relationship_definitions: Mapping[str, RelationshipDefinition] | None = None,
        transitive_relationships: set[frozenset[str]] | None = None,
    ) -> None:
        self._entities = MappingProxyType(dict(entities))
        self._relationships = frozenset(relationships)
        self._relationship_definitions = MappingProxyType(
            dict(relationship_definitions or {})
        )
        self._transitive_relationships = frozenset(transitive_relationships or set())

    @property
    def entities(self) -> Mapping[str, EntityDefinition]:
        return self._entities

    @property
    def relationships(self) -> frozenset[frozenset[str]]:
        """Return entity pairs approved for relationship-aware operations."""
        return self._relationships

    @property
    def relationship_definitions(self) -> Mapping[str, RelationshipDefinition]:
        """Return all documented relationships, including unapproved ones."""
        return self._relationship_definitions

    @property
    def transitive_relationships(self) -> frozenset[frozenset[str]]:
        """Return explicitly approved entity pairs with reviewed multi-hop paths."""
        return self._transitive_relationships

    def get_entity(self, entity: str) -> EntityDefinition:
        try:
            return self._entities[entity]
        except KeyError:
            raise ValueError(f"Unsupported LMS entity: {entity}") from None

    def get_field(self, entity: str, field: str) -> FieldDefinition:
        definition = self.get_entity(entity)
        try:
            return definition.fields[field]
        except KeyError:
            raise ValueError(
                f"Unknown LMS field: {entity}.{field}"
            ) from None

    def get_relationship(self, name: str) -> RelationshipDefinition:
        try:
            return self._relationship_definitions[name]
        except KeyError:
            raise ValueError(f"Unknown LMS relationship: {name}") from None

    def are_related(self, first: str, second: str) -> bool:
        self.get_entity(first)
        self.get_entity(second)
        if first == second:
            return True
        # Legacy registries have no directional relationship metadata; retain
        # their explicit pair allowlist. Oracle registries must validate the
        # executable join direction and explicitly allowlist every multi-hop
        # path rather than accepting a route the adapter cannot safely execute.
        if not self._relationship_definitions:
            return frozenset({first, second}) in self._relationships
        try:
            self.get_join_path(first, second)
        except ValueError:
            return False
        return True

    def get_join_path(
        self, first: str, second: str
    ) -> tuple[RelationshipDefinition, ...]:
        """Return a direct approved path or an explicitly allowlisted multi-hop path."""
        self.get_entity(first)
        self.get_entity(second)
        if first == second:
            return ()

        adjacency: dict[str, list[tuple[str, RelationshipDefinition]]] = {
            name: [] for name in self._entities
        }
        for relationship in self._relationship_definitions.values():
            if not relationship.approved:
                continue
            adjacency[relationship.left_entity].append(
                (relationship.right_entity, relationship)
            )
            # INNER joins preserve neither side and are executable in either
            # direction. LEFT OUTER joins preserve the declared left entity.
            if relationship.join_type == "inner":
                adjacency[relationship.right_entity].append(
                    (relationship.left_entity, relationship)
                )

        queue = deque([(first, ())])
        visited = {first}
        while queue:
            entity, path = queue.popleft()
            for neighbor, relationship in adjacency[entity]:
                if neighbor in visited:
                    continue
                next_path = (*path, relationship)
                if neighbor == second:
                    pair = frozenset({first, second})
                    if (
                        len(next_path) == 1 and pair in self._relationships
                    ) or (
                        len(next_path) > 1 and pair in self._transitive_relationships
                    ):
                        return next_path
                    continue
                visited.add(neighbor)
                queue.append((neighbor, next_path))
        for relationship in self._relationship_definitions.values():
            if (
                relationship.approved
                and relationship.join_type == "left_outer"
                and relationship.left_entity == second
                and relationship.right_entity == first
            ):
                raise ValueError(
                    "Cannot traverse this LEFT OUTER relationship from the "
                    f"non-preserved side: {relationship.left_entity} is the "
                    "preserved left entity."
                )
        raise ValueError(f"No approved join path between {first} and {second}")


def _field(
    name: str,
    label: str,
    data_type: str,
    *,
    displayable: bool = False,
    filterable: bool = False,
    sortable: bool = False,
) -> FieldDefinition:
    return FieldDefinition(
        name=name,
        label=label,
        data_type=data_type,
        displayable=displayable,
        filterable=filterable,
        sortable=sortable,
    )


def _entity(name: str, fields: tuple[FieldDefinition, ...]) -> EntityDefinition:
    return EntityDefinition(
        name=name,
        fields=MappingProxyType({field.name: field for field in fields}),
    )


_ALL_CASE_FIELDS = (
    _field("id", "ID", "numeric"),
    _field("case_number", "Case Number", "text", displayable=True, filterable=True, sortable=True),
    _field("title", "Case Title", "text", displayable=True, filterable=True, sortable=True),
    _field("category", "Case Type", "text", displayable=True, filterable=True, sortable=True),
    _field("status", "Case Status", "text", displayable=True, filterable=True, sortable=True),
    _field("court_name", "Court Name", "text", displayable=True, filterable=True, sortable=True),
    _field("filing_date", "Filing Date", "date", displayable=True, filterable=True, sortable=True),
    _field("next_hearing", "Next Hearing Date", "date", displayable=True, filterable=True, sortable=True),
    _field("advocate_id", "Advocate ID", "numeric"),
)

_ALL_ADVOCATE_FIELDS = (
    _field("id", "ID", "numeric"),
    _field("name", "Advocate Name", "text", displayable=True, filterable=True, sortable=True),
    _field("enrollment_number", "Enrollment Number", "text", displayable=True, filterable=True, sortable=True),
    _field("contact", "Contact", "text", displayable=True, filterable=True),
)

_ALL_CONSUMER_FIELDS = (
    _field("id", "ID", "numeric"),
    _field("reference_number", "Reference Number", "text", displayable=True, filterable=True, sortable=True),
    _field("consumer_name", "Consumer Name", "text", displayable=True, filterable=True, sortable=True),
    _field("billing_status", "Billing Status", "text", displayable=True, filterable=True, sortable=True),
    _field("outstanding_amount", "Outstanding Amount", "numeric", displayable=True, filterable=True, sortable=True),
    _field("meter_reading", "Meter Reading", "numeric", displayable=True, filterable=True, sortable=True),
)


SCHEMA_REGISTRY = SchemaRegistry(
    entities={
        "case": _entity("case", _ALL_CASE_FIELDS),
        "advocate": _entity("advocate", _ALL_ADVOCATE_FIELDS),
        "consumer": _entity("consumer", _ALL_CONSUMER_FIELDS),
    },
    relationships={frozenset({"case", "advocate"})},
)


__all__ = [
    "SCHEMA_REGISTRY",
    "EntityDefinition",
    "FieldDefinition",
    "RelationshipDefinition",
    "SchemaRegistry",
]
