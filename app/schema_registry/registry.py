"""Technology-independent metadata for entities exposed to Smart Search.

These definitions describe the local development schema only. Production LMS
metadata must be reviewed against the approved LMS API or Oracle schema.
"""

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


@dataclass(frozen=True, slots=True)
class EntityDefinition:
    name: str
    fields: Mapping[str, FieldDefinition]
    physical_table: str | None = None
    key_columns: tuple[str, ...] = ()
    key_review: str | None = None


class SchemaRegistry:
    def __init__(
        self,
        entities: Mapping[str, EntityDefinition],
        relationships: set[frozenset[str]],
    ) -> None:
        self._entities = MappingProxyType(dict(entities))
        self._relationships = frozenset(relationships)

    @property
    def entities(self) -> Mapping[str, EntityDefinition]:
        return self._entities

    @property
    def relationships(self) -> frozenset[frozenset[str]]:
        return self._relationships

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

    def are_related(self, first: str, second: str) -> bool:
        return first == second or frozenset({first, second}) in self._relationships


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
    "SchemaRegistry",
]
