import re

import pytest

from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY
from app.search import validator
from app.search.schemas import (
    FieldReference,
    FilterCondition,
    ResultTablePlan,
    SearchPlan,
)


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





def test_every_physical_oracle_filterable_field_compiles_each_supported_operator():
    from sqlalchemy import Column, Date, MetaData, Numeric, String, Table
    from sqlalchemy.dialects import oracle

    from app.data_access.oracle_adapter import (
        OracleFieldReference,
        OracleFilter,
        OracleQuery,
        OracleReadOnlyDataAccess,
    )

    adapter = object.__new__(OracleReadOnlyDataAccess)
    adapter._registry = ORACLE_SCHEMA_REGISTRY
    checked = 0
    for entity_name, entity in ORACLE_SCHEMA_REGISTRY.entities.items():
        physical_columns = set(entity.key_columns)
        for field in entity.fields.values():
            if not field.virtual:
                assert field.physical_column
                physical_columns.add(field.physical_column)
        physical_types = {
            field.physical_column: (
                Numeric if field.data_type == "numeric"
                else Date if field.data_type == "date"
                else String
            )
            for field in entity.fields.values()
            if not field.virtual
        }
        table = Table(
            entity.physical_table,
            MetaData(),
            *[
                Column(name, physical_types.get(name, String))
                for name in sorted(physical_columns)
                if name != "ROWID"
            ],
        )
        for field_name, field in entity.fields.items():
            if not field.filterable or field.virtual:
                continue
            for operator, value in _operator_cases(field.data_type):
                request = OracleQuery(
                    entity=entity_name,
                    columns=(OracleFieldReference(entity_name, field_name),),
                    filters=(OracleFilter(field_name, operator, value),),
                    limit=10,
                )
                statement = adapter._build_statement(table, request)
                compiled = statement.compile(dialect=oracle.dialect())
                sql = str(compiled).upper()
                assert re.search(r"\bWHERE\b", sql), (entity_name, field_name, operator)
                if operator not in {"is_null", "is_not_null", "is_empty", "is_not_empty"}:
                    assert compiled.params, (entity_name, field_name, operator)
                checked += 1
    assert checked > 500

def test_cibs_aggregate_filters_are_restricted_to_reconcile_cases():
    condition = FilterCondition(
        entity="case",
        field="cibs_reference_no",
        operator="equals",
        value="01-11561-0126100",
    )
    invalid = SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Case Search",
                base_entity="case",
                columns=[FieldReference(entity="case", field="case_number")],
                filters=[condition],
            )
        ],
        explanation="Invalid generic use of CIBS aggregate fields.",
    )
    with pytest.raises(ValueError, match="only in the Reconcile Cases"):
        validator.validate_search_plan(invalid)

    valid = SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Reconcile Cases",
                base_entity="case",
                columns=[FieldReference(entity="case", field="case_number")],
                filters=[condition],
            )
        ],
        explanation="CIBS aggregate filter in its approved report.",
    )
    validator.validate_search_plan(valid)


def test_cibs_aggregate_sort_is_restricted_to_reconcile_cases():
    from app.search.schemas import SortCondition

    plan = SearchPlan(
        result_tables=[
            ResultTablePlan(
                title="Case Search",
                base_entity="case",
                columns=[FieldReference(entity="case", field="case_number")],
                sort_by=[
                    SortCondition(
                        entity="case",
                        field="cibs_outstanding_deferred",
                        direction="desc",
                    )
                ],
            )
        ],
        explanation="Invalid generic CIBS sort.",
    )
    with pytest.raises(ValueError, match="only in the Reconcile Cases"):
        validator.validate_search_plan(plan)



def test_every_physical_oracle_filterable_field_builds_a_null_predicate():
    from sqlalchemy import Column, Date, MetaData, Numeric, String, Table
    from sqlalchemy.dialects import oracle

    from app.data_access.oracle_adapter import (
        OracleFieldReference,
        OracleFilter,
        OracleQuery,
        OracleReadOnlyDataAccess,
    )

    adapter = object.__new__(OracleReadOnlyDataAccess)
    adapter._registry = ORACLE_SCHEMA_REGISTRY
    checked = 0
    for entity_name, entity in ORACLE_SCHEMA_REGISTRY.entities.items():
        physical_columns = set(entity.key_columns)
        for field in entity.fields.values():
            if field.virtual:
                continue
            assert field.physical_column
            physical_columns.add(field.physical_column)
        physical_types = {
            field.physical_column: (
                Numeric if field.data_type == "numeric"
                else Date if field.data_type == "date"
                else String
            )
            for field in entity.fields.values()
            if not field.virtual
        }
        table = Table(
            entity.physical_table,
            MetaData(),
            *[
                Column(name, physical_types.get(name, String))
                for name in sorted(physical_columns)
                if name != "ROWID"
            ],
        )
        for field_name, field in entity.fields.items():
            if not field.filterable or field.virtual:
                continue
            request = OracleQuery(
                entity=entity_name,
                columns=(OracleFieldReference(entity_name, field_name),),
                filters=(OracleFilter(field_name, "is_null"),),
                limit=10,
            )
            statement = adapter._build_statement(table, request)
            sql = str(statement.compile(dialect=oracle.dialect())).upper()
            assert " IS NULL" in sql
            checked += 1
    assert checked > 200


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_numeric_filter_validation_rejects_non_finite_floats(value):
    with pytest.raises(ValueError, match="must be finite"):
        validator.validate_numeric_value(value)


def test_numeric_filter_validation_accepts_finite_decimal_values():
    from decimal import Decimal

    validator.validate_numeric_value(Decimal("123.45"))


def test_numeric_filter_validation_rejects_non_finite_decimal_values():
    from decimal import Decimal

    with pytest.raises(ValueError, match="must be finite"):
        validator.validate_numeric_value(Decimal("NaN"))
