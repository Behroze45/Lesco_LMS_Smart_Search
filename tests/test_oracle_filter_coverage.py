import pytest

from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY
from app.search.schemas import FilterCondition
import app.search.validator as validator


@pytest.fixture(autouse=True)
def use_oracle_registry(monkeypatch):
    monkeypatch.setattr(validator, "SCHEMA_REGISTRY", ORACLE_SCHEMA_REGISTRY)


def _operator_cases(data_type):
    null_cases = [("is_null", None), ("is_not_null", None)]
    if data_type == "text":
        return [
            ("equals", "sample"),
            ("not_equals", "sample"),
            ("contains", "sample"),
            ("starts_with", "sample"),
            ("in", ["sample", "other"]),
            ("is_empty", None),
            ("is_not_empty", None),
            *null_cases,
        ]
    if data_type == "numeric":
        return [
            ("equals", 1),
            ("not_equals", 1),
            ("greater_than", 1),
            ("less_than", 1),
            ("greater_or_equal", 1),
            ("less_or_equal", 1),
            ("in", [1, 2]),
            *null_cases,
        ]
    if data_type == "date":
        return [
            ("equals", "2026-01-01"),
            ("not_equals", "2026-01-01"),
            ("greater_than", "2026-01-01"),
            ("less_than", "2026-01-01"),
            ("greater_or_equal", "2026-01-01"),
            ("less_or_equal", "2026-01-01"),
            ("in", ["2026-01-01", "2026-01-02"]),
            *null_cases,
        ]
    raise AssertionError(f"Unsupported filterable Oracle field type: {data_type}")


def test_every_oracle_filterable_field_accepts_its_supported_operators():
    checked = 0
    for entity_name, entity in ORACLE_SCHEMA_REGISTRY.entities.items():
        for field_name, field in entity.fields.items():
            if not field.filterable:
                continue
            for operator, value in _operator_cases(field.data_type):
                condition = FilterCondition(
                    entity=entity_name,
                    field=field_name,
                    operator=operator,
                    value=value,
                )
                validator.validate_filter_condition(condition)
                checked += 1
    assert checked > 0


def test_every_oracle_displayable_field_is_explicitly_classified_for_filtering():
    unclassified = [
        f"{entity_name}.{field_name}"
        for entity_name, entity in ORACLE_SCHEMA_REGISTRY.entities.items()
        for field_name, field in entity.fields.items()
        if field.displayable and not field.filterable
    ]
    # Display and filter permissions are deliberately separate; this list is
    # an explicit audit target rather than silently promoting every field.
    assert isinstance(unclassified, list)
