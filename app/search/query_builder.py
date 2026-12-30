from datetime import date

from sqlalchemy import or_

from app.core.config import settings
from app.database.models import Advocate, Case, Consumer
from app.schema_registry.registry import SCHEMA_REGISTRY
from app.search.schemas import SearchPlan, SearchResultTable

# This mapping belongs to the SQLAlchemy adapter, not the shared schema metadata.
ENTITY_MODELS = {
    "case": Case,
    "advocate": Advocate,
    "consumer": Consumer,
}


def get_model(entity: str):
    SCHEMA_REGISTRY.get_entity(entity)
    try:
        return ENTITY_MODELS[entity]
    except KeyError:
        raise ValueError(f"No SQLAlchemy model configured for entity: {entity}") from None


def get_column(entity: str, field: str):
    definition = SCHEMA_REGISTRY.get_field(entity, field)
    model = get_model(entity)
    return getattr(model, definition.name)


def entity_field_type(entity: str, field: str) -> str:
    return SCHEMA_REGISTRY.get_field(entity, field).data_type


def apply_relationship_join(query, base_entity: str, target_entity: str):
    if base_entity == target_entity:
        return query
    if {base_entity, target_entity} == {"case", "advocate"}:
        from app.database.models import Advocate, Case

        if base_entity == "case":
            return query.outerjoin(Advocate, Case.advocate_id == Advocate.id)
        return query.outerjoin(Case, Case.advocate_id == Advocate.id)
    raise ValueError(
        f"Unsupported relationship: {base_entity} to {target_entity}"
    )


def convert_filter_value(entity: str, field: str, value):
    if entity_field_type(entity, field) != "date":
        return value
    if isinstance(value, list):
        return [date.fromisoformat(item) for item in value]
    if isinstance(value, str):
        return date.fromisoformat(value)
    return value


def build_filter_expression(condition):
    column = get_column(condition.entity, condition.field)
    operator = condition.operator
    value = convert_filter_value(
        condition.entity, condition.field, condition.value
    )
    field_type = entity_field_type(condition.entity, condition.field)

    if operator == "is_null":
        return column.is_(None)
    if operator == "is_not_null":
        return column.is_not(None)
    if operator == "is_empty":
        if field_type == "text":
            return or_(column.is_(None), column == "")
        return column.is_(None)
    if operator == "is_not_empty":
        if field_type == "text":
            return column.is_not(None) & (column != "")
        return column.is_not(None)
    if operator == "in":
        return column.in_(value)
    if operator == "equals":
        return column == value
    if operator == "not_equals":
        return column != value
    if operator == "contains":
        escaped = value.replace("!", "!!")
        escaped = escaped.replace("%", "!%").replace("_", "!_")
        return column.ilike(f"%{escaped}%", escape="!")
    if operator == "starts_with":
        escaped = value.replace("!", "!!")
        escaped = escaped.replace("%", "!%").replace("_", "!_")
        return column.ilike(f"{escaped}%", escape="!")
    if operator == "greater_than":
        return column > value
    if operator == "less_than":
        return column < value
    if operator == "greater_or_equal":
        return column >= value
    if operator == "less_or_equal":
        return column <= value
    raise ValueError(f"Unsupported filter operator: {operator}")


def make_column_headers(columns) -> list[str]:
    labels = [
        SCHEMA_REGISTRY.get_field(item.entity, item.field).label
        for item in columns
    ]
    headers = []
    for reference, label in zip(columns, labels):
        if sum(item.field == reference.field for item in columns) > 1:
            label = f"{reference.entity.title()} {label}"
        headers.append(label)
    return headers


def format_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def search_table_records(db, table_plan, *, offset: int = 0):
    base_entity = table_plan.base_entity
    base_model = get_model(base_entity)
    required_entities = {
        reference.entity for reference in table_plan.columns
    }
    required_entities.update(
        condition.entity
        for condition in [*table_plan.filters, *table_plan.any_of]
    )
    required_entities.update(sort.entity for sort in table_plan.sort_by)

    query = db.query(base_model)
    for entity in sorted(required_entities):
        if entity != base_entity:
            query = apply_relationship_join(query, base_entity, entity)

    selected_columns = [
        get_column(reference.entity, reference.field)
        for reference in table_plan.columns
    ]
    query = query.with_entities(base_model.id, *selected_columns)

    for condition in table_plan.filters:
        query = query.filter(build_filter_expression(condition))
    if table_plan.any_of:
        query = query.filter(or_(*[
            build_filter_expression(condition)
            for condition in table_plan.any_of
        ]))

    for sort in table_plan.sort_by:
        column = get_column(sort.entity, sort.field)
        query = query.order_by(
            column.desc() if sort.direction == "desc" else column.asc()
        )

    query = query.distinct().offset(offset).limit(
        min(table_plan.limit, settings.query_max_limit)
    )
    records = query.all()
    headers = make_column_headers(table_plan.columns)
    rows = [
        {
            header: format_value(value)
            for header, value in zip(headers, record[1:])
        }
        for record in records
    ]
    return SearchResultTable(columns=headers, rows=rows)


def execute_search_plan(
    db, plan: SearchPlan, *, offsets: dict[int, int] | None = None
):
    offsets = offsets or {}
    if any(
        not isinstance(index, int)
        or index < 0
        or not isinstance(offset, int)
        or offset < 0
        for index, offset in offsets.items()
    ):
        raise ValueError("Result-table offsets must be non-negative integers.")
    if any(index >= len(plan.result_tables) for index in offsets):
        raise ValueError("Result-table offset index is outside the search plan.")
    return [
        {
            "title": table_plan.title,
            "table": search_table_records(
                db, table_plan, offset=offsets.get(index, 0)
            ),
        }
        for index, table_plan in enumerate(plan.result_tables)
    ]
