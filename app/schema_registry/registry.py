"""Central metadata registry for entities exposed to Smart Search.

The current definitions describe the local development models only. Production
LMS metadata must be reviewed against the approved Oracle schema before use.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from sqlalchemy import Boolean, Date, DateTime, Integer, Numeric, String, Text

from app.database.models import Advocate, Case, Consumer


@dataclass(frozen=True, slots=True)
class FieldDefinition:
    name: str
    label: str
    data_type: str
    displayable: bool = False
    filterable: bool = False
    sortable: bool = False


@dataclass(frozen=True, slots=True)
class EntityDefinition:
    name: str
    model: type
    fields: Mapping[str, FieldDefinition]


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


_LABELS = {
    "case_number": "Case Number",
    "title": "Case Title",
    "category": "Case Type",
    "status": "Case Status",
    "court_name": "Court Name",
    "filing_date": "Filing Date",
    "next_hearing": "Next Hearing Date",
    "name": "Advocate Name",
    "enrollment_number": "Enrollment Number",
    "contact": "Contact",
    "reference_number": "Reference Number",
    "consumer_name": "Consumer Name",
    "billing_status": "Billing Status",
    "outstanding_amount": "Outstanding Amount",
    "meter_reading": "Meter Reading",
}

_DISPLAYABLE = {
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

_FILTERABLE = {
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

_SORTABLE = {
    "case": {
        "case_number", "title", "category", "status", "court_name",
        "filing_date", "next_hearing",
    },
    "advocate": {"name", "enrollment_number"},
    "consumer": {
        "reference_number", "consumer_name", "billing_status",
        "outstanding_amount", "meter_reading",
    },
}


def _field_type(column_type) -> str:
    if isinstance(column_type, (Date, DateTime)):
        return "date"
    if isinstance(column_type, (Integer, Numeric)):
        return "numeric"
    if isinstance(column_type, Boolean):
        return "boolean"
    if isinstance(column_type, (String, Text)):
        return "text"
    return "unknown"


def _entity_definition(name: str, model: type) -> EntityDefinition:
    fields = {}
    for column in model.__table__.columns:
        field_name = column.name
        fields[field_name] = FieldDefinition(
            name=field_name,
            label=_LABELS.get(
                field_name,
                field_name.replace("_", " ").title(),
            ),
            data_type=_field_type(column.type),
            displayable=field_name in _DISPLAYABLE.get(name, set()),
            filterable=field_name in _FILTERABLE.get(name, set()),
            sortable=field_name in _SORTABLE.get(name, set()),
        )
    return EntityDefinition(name, model, MappingProxyType(fields))


SCHEMA_REGISTRY = SchemaRegistry(
    entities={
        "case": _entity_definition("case", Case),
        "advocate": _entity_definition("advocate", Advocate),
        "consumer": _entity_definition("consumer", Consumer),
    },
    relationships={frozenset({"case", "advocate"})},
)


__all__ = [
    "SCHEMA_REGISTRY",
    "EntityDefinition",
    "FieldDefinition",
    "SchemaRegistry",
]
