"""Fail-closed Oracle query execution with registry-approved joins.

Every identifier is resolved through the reviewed Oracle registry. Join paths
are obtained only from explicitly approved relationship metadata, and queries
run inside read-only Oracle transactions.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import MetaData, Table, and_, or_, select
from sqlalchemy.engine import Engine

from app.core.config import settings
from app.database.oracle_lms_schema import ORACLE_ENTITIES
from app.database.oracle_metadata import enable_read_only_transactions
from app.schema_registry.oracle_registry import ORACLE_SCHEMA_REGISTRY
from app.schema_registry.registry import SchemaRegistry
from app.search.schemas import SearchPlan, SearchResultTable

MAX_COLUMNS = 100
MAX_FILTERS = 20
MAX_IN_VALUES = 100
MAX_TEXT_LENGTH = 500
MAX_OFFSET = 100_000


@dataclass(frozen=True, slots=True)
class OracleFieldReference:
    entity: str
    field: str


@dataclass(frozen=True, slots=True)
class OracleFilter:
    field: str
    operator: str
    value: Any = None
    entity: str | None = None


@dataclass(frozen=True, slots=True)
class OracleSort:
    field: str
    direction: str = "asc"
    entity: str | None = None


@dataclass(frozen=True, slots=True)
class OracleQuery:
    entity: str
    columns: tuple[str | OracleFieldReference, ...]
    filters: tuple[OracleFilter, ...] = ()
    any_of: tuple[OracleFilter, ...] = ()
    sort_by: tuple[OracleSort, ...] = ()
    limit: int = settings.query_default_limit
    offset: int = 0
    title: str = "Search Results"


class OracleReadOnlyDataAccess:
    """Execute allowlisted Oracle SELECT statements; never writes."""

    def __init__(
        self,
        engine: Engine,
        *,
        registry: SchemaRegistry = ORACLE_SCHEMA_REGISTRY,
        schema: str | None = None,
    ) -> None:
        if engine.dialect.name != "oracle":
            raise ValueError("OracleReadOnlyDataAccess requires an Oracle engine.")
        self._engine = engine
        self._registry = registry
        self._schema = schema
        enable_read_only_transactions(engine)

    def _validate(self, request: OracleQuery) -> None:
        entity = self._registry.get_entity(request.entity)
        if not entity.physical_table or not entity.key_columns:
            raise ValueError("Oracle entity has no reviewed physical table/key.")
        if not 1 <= len(request.columns) <= MAX_COLUMNS:
            raise ValueError(f"Select between 1 and {MAX_COLUMNS} columns.")
        if len(request.columns) != len(set(request.columns)):
            raise ValueError("Duplicate selected fields are not allowed.")
        if len(request.filters) + len(request.any_of) > MAX_FILTERS:
            raise ValueError(f"At most {MAX_FILTERS} filters are allowed.")
        if request.any_of and len(request.any_of) < 2:
            raise ValueError("The any_of group requires at least two conditions.")
        if len(request.sort_by) > 5:
            raise ValueError("At most 5 sort fields are allowed.")
        if not 1 <= request.limit <= settings.query_max_limit:
            raise ValueError(
                f"Limit must be between 1 and {settings.query_max_limit}."
            )
        if (
            isinstance(request.offset, bool)
            or not isinstance(request.offset, int)
            or not 0 <= request.offset <= MAX_OFFSET
        ):
            raise ValueError(f"Offset must be between 0 and {MAX_OFFSET}.")

        column_refs = [
            self._column_reference(request.entity, item) for item in request.columns
        ]
        if len(column_refs) != len(set(column_refs)):
            raise ValueError("Duplicate selected fields are not allowed.")
        referenced_entities = {item.entity for item in column_refs}
        referenced_entities.update(
            item.entity or request.entity
            for item in (*request.filters, *request.any_of, *request.sort_by)
        )
        for target in referenced_entities:
            self._registry.get_join_path(request.entity, target)

        for reference in column_refs:
            field = self._registry.get_field(reference.entity, reference.field)
            if not field.displayable:
                raise ValueError(
                    f"Field {reference.entity}.{reference.field} is not displayable."
                )
        for item in (*request.filters, *request.any_of):
            entity = item.entity or request.entity
            field = self._registry.get_field(entity, item.field)
            if not field.filterable:
                raise ValueError(
                    f"Field {entity}.{item.field} is not filterable."
                )
            self._validate_filter(field.data_type, item)
        for item in request.sort_by:
            entity = item.entity or request.entity
            field = self._registry.get_field(entity, item.field)
            if not field.sortable:
                raise ValueError(
                    f"Field {entity}.{item.field} is not sortable."
                )
            if item.direction not in {"asc", "desc"}:
                raise ValueError("Sort direction must be 'asc' or 'desc'.")

    @staticmethod
    def _column_reference(
        base_entity: str, item: str | OracleFieldReference
    ) -> OracleFieldReference:
        if isinstance(item, OracleFieldReference):
            return item
        return OracleFieldReference(base_entity, item)

    @staticmethod
    def _validate_filter(data_type: str, item: OracleFilter) -> None:
        operator = item.operator
        null_operators = {"is_null", "is_not_null", "is_empty", "is_not_empty"}
        if operator in null_operators:
            if operator in {"is_empty", "is_not_empty"} and data_type != "text":
                raise ValueError(f"{operator} is supported only for text fields.")
            if item.value is not None:
                raise ValueError(f"{operator} does not accept a value.")
            return
        if operator not in {
            "equals", "not_equals", "contains", "starts_with", "in",
            "greater_than", "less_than", "greater_or_equal", "less_or_equal",
        }:
            raise ValueError(f"Unsupported Oracle filter operator: {operator}.")
        values = item.value if operator == "in" else [item.value]
        if operator == "in":
            if not isinstance(values, (list, tuple)) or not values:
                raise ValueError("'in' requires a non-empty list.")
            if len(values) > MAX_IN_VALUES:
                raise ValueError(f"'in' supports at most {MAX_IN_VALUES} values.")
        elif isinstance(item.value, (list, tuple, dict, set)) or item.value is None:
            raise ValueError(f"{operator} requires one non-null scalar value.")

        for value in values:
            if data_type == "text":
                if not isinstance(value, str):
                    raise TypeError("Text filters require string values.")
                if len(value) > MAX_TEXT_LENGTH:
                    raise ValueError("Text filter values exceed 500 characters.")
                if operator in {
                    "greater_than", "less_than",
                    "greater_or_equal", "less_or_equal",
                }:
                    raise ValueError("Ordered comparisons are not supported for text.")
            elif data_type == "numeric":
                if isinstance(value, bool) or not isinstance(
                    value, (int, float, Decimal)
                ):
                    raise TypeError("Numeric filters require numeric values.")
                if operator in {"contains", "starts_with"}:
                    raise ValueError(f"{operator} is not supported for numeric fields.")
            elif data_type == "date":
                if isinstance(value, str):
                    try:
                        date.fromisoformat(value)
                    except ValueError:
                        raise ValueError(
                            "Date filters require YYYY-MM-DD values."
                        ) from None
                elif not isinstance(value, (date, datetime)):
                    raise TypeError("Date filters require YYYY-MM-DD values.")
                if operator in {"contains", "starts_with"}:
                    raise ValueError(f"{operator} is not supported for date fields.")
            else:
                raise ValueError(f"Unsupported Oracle field type: {data_type}.")

    @staticmethod
    def _filter_expression(column, data_type: str, item: OracleFilter):
        operator = item.operator
        value = item.value
        if operator == "is_null":
            return column.is_(None)
        if operator == "is_not_null":
            return column.is_not(None)
        if operator == "is_empty":
            return or_(column.is_(None), column == "")
        if operator == "is_not_empty":
            return column.is_not(None) & (column != "")
        if data_type == "date":
            if isinstance(value, str):
                value = date.fromisoformat(value)
            elif isinstance(value, (list, tuple)):
                value = [
                    date.fromisoformat(v) if isinstance(v, str) else v
                    for v in value
                ]
        if operator == "in":
            return column.in_(value)
        if operator == "equals":
            return column == value
        if operator == "not_equals":
            return column != value
        if operator in {"contains", "starts_with"}:
            escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            pattern = f"%{escaped}%" if operator == "contains" else f"{escaped}%"
            return column.ilike(pattern, escape="!")
        if operator == "greater_than":
            return column > value
        if operator == "less_than":
            return column < value
        if operator == "greater_or_equal":
            return column >= value
        if operator == "less_or_equal":
            return column <= value
        raise ValueError(f"Unsupported Oracle filter operator: {operator}.")

    def _build_statement(self, table: Table, request: OracleQuery):
        selected = [
            table.c[
                self._registry.get_field(
                    request.entity, self._column_reference(request.entity, item).field
                ).physical_column
            ].label(f"result_{index}")
            for index, item in enumerate(request.columns)
        ]
        statement = select(*selected).select_from(table)
        conditions = [
            self._filter_expression(
                table.c[
                    self._registry.get_field(
                        request.entity, item.field
                    ).physical_column
                ],
                self._registry.get_field(request.entity, item.field).data_type,
                item,
            )
            for item in request.filters
        ]
        if conditions:
            statement = statement.where(and_(*conditions))
        if request.any_of:
            any_conditions = [
                self._filter_expression(
                    table.c[self._registry.get_field(request.entity, item.field).physical_column],
                    self._registry.get_field(request.entity, item.field).data_type,
                    item,
                )
                for item in request.any_of
            ]
            statement = statement.where(or_(*any_conditions))
        ordered_columns = set()
        for item in request.sort_by:
            field = self._registry.get_field(request.entity, item.field)
            column = table.c[field.physical_column]
            statement = statement.order_by(
                column.desc() if item.direction == "desc" else column.asc()
            )
            ordered_columns.add(field.physical_column)

        # Stable key tie-breakers prevent rows moving between OFFSET pages
        # when the user-selected sort field contains duplicate values.
        for key_column in self._registry.get_entity(request.entity).key_columns:
            if key_column not in ordered_columns:
                statement = statement.order_by(table.c[key_column].asc())

        return statement.offset(request.offset).limit(request.limit)

    def execute_search_plan(self, plan: SearchPlan) -> list[dict[str, Any]]:
        """Translate validated logical plans into allowlisted Oracle SELECTs."""
        results: list[dict[str, Any]] = []
        for table in plan.result_tables:
            request = OracleQuery(
                entity=table.base_entity,
                columns=tuple(
                    OracleFieldReference(item.entity, item.field)
                    for item in table.columns
                ),
                filters=tuple(
                    OracleFilter(
                        item.field, item.operator, item.value,
                        entity=(
                            item.entity if item.entity != table.base_entity else None
                        ),
                    )
                    for item in table.filters
                ),
                any_of=tuple(
                    OracleFilter(
                        item.field, item.operator, item.value, entity=item.entity
                    )
                    for item in table.any_of
                ),
                sort_by=tuple(
                    OracleSort(
                        item.field, item.direction,
                        entity=(
                            item.entity if item.entity != table.base_entity else None
                        ),
                    )
                    for item in table.sort_by
                ),
                limit=table.limit,
                title=table.title,
            )
            results.extend(self.execute_search(request))
        return results

    def execute_search(self, request: OracleQuery) -> list[dict[str, Any]]:
        """Run one reviewed Oracle SELECT and normalize its result."""
        self._validate(request)
        column_refs = [
            self._column_reference(request.entity, item) for item in request.columns
        ]
        referenced_entities = {request.entity}
        referenced_entities.update(item.entity for item in column_refs)
        referenced_entities.update(
            item.entity or request.entity
            for item in (*request.filters, *request.any_of, *request.sort_by)
        )
        # Reflect intermediate entities on approved paths as well as explicitly
        # selected entities; a valid path may contain bridge entities.
        for target in tuple(referenced_entities):
            for relationship in self._registry.get_join_path(request.entity, target):
                referenced_entities.add(relationship.left_entity)
                referenced_entities.add(relationship.right_entity)
        metadata = MetaData()
        with self._engine.connect() as connection, connection.begin():
            tables = {}
            for entity_name in referenced_entities:
                mapping = ORACLE_ENTITIES[entity_name]
                definition = self._registry.get_entity(entity_name)
                tables[entity_name] = Table(
                    definition.physical_table,
                    metadata,
                    schema=mapping.schema or self._schema,
                    autoload_with=connection,
                )
            if len(referenced_entities) == 1:
                statement = self._build_statement(tables[request.entity], request)
            else:
                statement = self._build_joined_statement(tables, request)
            records = connection.execute(statement).mappings().all()

        labels = [
            self._registry.get_field(item.entity, item.field).label
            if item.entity == request.entity
            else (
                f"{item.entity.replace('_', ' ').title()} — "
                f"{self._registry.get_field(item.entity, item.field).label}"
            )
            for item in column_refs
        ]
        if len(labels) != len(set(labels)):
            raise ValueError("Selected fields produce duplicate result labels.")
        rows = []
        for record in records:
            row = {}
            for index, label in enumerate(labels):
                value = record[f"result_{index}"]
                if isinstance(value, (date, datetime)):
                    value = value.isoformat()
                row[label] = "" if value is None else str(value)
            rows.append(row)
        return [{"title": request.title, "table": SearchResultTable(
            columns=labels, rows=rows
        )}]

    def _build_joined_statement(
        self, tables: dict[str, Table], request: OracleQuery
    ):
        """Build joins exclusively from approved registry paths and fixed metadata."""
        paths = [
            self._registry.get_join_path(request.entity, target)
            for target in sorted(tables)
            if target != request.entity
        ]
        ordered_relationships = []
        seen = set()
        connected = {request.entity}
        for path in paths:
            for relationship in path:
                if relationship.name in seen:
                    continue
                if (
                    relationship.left_entity in connected
                    and relationship.right_entity not in connected
                ):
                    next_entity = relationship.right_entity
                elif (
                    relationship.right_entity in connected
                    and relationship.left_entity not in connected
                ):
                    next_entity = relationship.left_entity
                else:
                    # A path edge may connect two already joined nodes; it is
                    # unnecessary for a simple tree and is rejected fail-closed.
                    if (
                        relationship.left_entity in connected
                        and relationship.right_entity in connected
                    ):
                        continue
                    raise ValueError("Approved join paths do not form a safe join tree.")
                ordered_relationships.append(relationship)
                connected.add(next_entity)
                seen.add(relationship.name)

        if connected != set(tables):
            raise ValueError("Could not construct a complete approved join tree.")

        references = [
            self._column_reference(request.entity, item) for item in request.columns
        ]
        selected = [
            tables[item.entity].c[
                self._registry.get_field(item.entity, item.field).physical_column
            ].label(f"result_{index}")
            for index, item in enumerate(references)
        ]
        statement = select(*selected).select_from(tables[request.entity])
        for relationship in ordered_relationships:
            # Row-level OFFSET/LIMIT is safe only when each base row can match
            # at most one row on the joined side. One-to-many and many-to-many
            # paths need parent-key pagination plus a separate child retrieval
            # strategy; reject them rather than silently splitting parent rows.
            if relationship.cardinality != "many_to_one":
                raise ValueError(
                    "One-to-many and many-to-many joins require a parent-key "
                    "pagination strategy and are not enabled."
                )
            left = tables[relationship.left_entity]
            right = tables[relationship.right_entity]
            if relationship.join_type not in {"inner", "left_outer"}:
                raise ValueError("Unsupported approved relationship join type.")
            condition = (
                left.c[relationship.left_column]
                == right.c[relationship.right_column]
            )
            # Determine the newly introduced side from the relationship path.
            already_joined = {request.entity}
            for prior in ordered_relationships:
                if prior is relationship:
                    break
                already_joined.update(
                    {prior.left_entity, prior.right_entity}
                )
            traversing_from_left = relationship.left_entity in already_joined
            if relationship.join_type == "left_outer" and not traversing_from_left:
                raise ValueError(
                    "LEFT OUTER relationships can only be traversed from their "
                    "preserved left entity."
                )
            next_table = right if traversing_from_left else left
            statement = statement.join(
                next_table, condition, isouter=relationship.join_type == "left_outer"
            )

        def expression(item: OracleFilter):
            target = item.entity or request.entity
            field = self._registry.get_field(target, item.field)
            return self._filter_expression(
                tables[target].c[field.physical_column], field.data_type, item
            )

        if request.filters:
            statement = statement.where(and_(*(expression(item) for item in request.filters)))
        if request.any_of:
            statement = statement.where(or_(*(expression(item) for item in request.any_of)))
        for item in request.sort_by:
            target = item.entity or request.entity
            field = self._registry.get_field(target, item.field)
            column = tables[target].c[field.physical_column]
            statement = statement.order_by(
                column.desc() if item.direction == "desc" else column.asc()
            )
        for key_column in self._registry.get_entity(request.entity).key_columns:
            statement = statement.order_by(tables[request.entity].c[key_column].asc())
        return statement.offset(request.offset).limit(request.limit)


__all__ = [
    "OracleFieldReference",
    "OracleFilter",
    "OracleQuery",
    "OracleReadOnlyDataAccess",
    "OracleSort",
]
