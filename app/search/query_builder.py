
from datetime import date

from sqlalchemy import or_

from app.database.models import Advocate, Case, Consumer
from app.search.schemas import SearchPlan, SearchResultTable

ENTITY_MODELS = {
    "case": Case,
    "advocate": Advocate,
    "consumer": Consumer,
}

DATE_FIELDS = {
    ("case", "filing_date"),
    ("case", "next_hearing"),
}

TEXT_FIELDS = {
    ("case", "case_number"),
    ("case", "title"),
    ("case", "category"),
    ("case", "status"),
    ("case", "court_name"),
    ("advocate", "name"),
    ("advocate", "enrollment_number"),
    ("advocate", "contact"),
    ("consumer", "reference_number"),
    ("consumer", "consumer_name"),
    ("consumer", "billing_status"),
}

FIELD_LABELS = {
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


def get_model(entity: str):
    try:
        return ENTITY_MODELS[entity]
    except KeyError:
        raise ValueError(f"Unsupported entity: {entity}") from None


def get_column(entity: str, field: str):
    model = get_model(entity)

    if field not in model.__table__.columns:
        raise ValueError(
            f"Unknown database field: {entity}.{field}"
        )

    return getattr(model, field)


def entity_field_type(entity: str, field: str) -> str:
    key = (entity, field)

    if key in DATE_FIELDS:
        return "date"

    if key in TEXT_FIELDS:
        return "text"

    return "numeric"


def apply_relationship_join(query, base_entity: str, target_entity: str):
    if base_entity == target_entity:
        return query

    if {base_entity, target_entity} == {"case", "advocate"}:
        if base_entity == "case":
            return query.outerjoin(
                Advocate,
                Case.advocate_id == Advocate.id,
            )

        return query.outerjoin(
            Case,
            Case.advocate_id == Advocate.id,
        )

    raise ValueError(
        f"Unsupported relationship: {base_entity} to {target_entity}"
    )


def convert_filter_value(entity: str, field: str, value):
    if (entity, field) not in DATE_FIELDS:
        return value

    if isinstance(value, list):
        return [
            date.fromisoformat(item)
            for item in value
        ]

    if isinstance(value, str):
        return date.fromisoformat(value)

    return value


def build_filter_expression(condition):
    column = get_column(
        condition.entity,
        condition.field,
    )

    operator = condition.operator
    value = convert_filter_value(
        condition.entity,
        condition.field,
        condition.value,
    )

    field_type = entity_field_type(
        condition.entity,
        condition.field,
    )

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
    headers = []

    for reference in columns:
        label = FIELD_LABELS.get(
            reference.field,
            reference.field.replace("_", " ").title(),
        )

        # Avoid ambiguous headers when two entities share a field name.
        if sum(
            item.field == reference.field
            for item in columns
        ) > 1:
            label = (
                f"{reference.entity.title()} {label}"
            )

        headers.append(label)

    return headers


def format_value(value) -> str:
    if value is None:
        return ""

    if isinstance(value, (date,)):
        return value.isoformat()

    return str(value)


def search_table_records(db, table_plan):
    base_entity = table_plan.base_entity
    base_model = get_model(base_entity)

    required_entities = {
        reference.entity
        for reference in table_plan.columns
    }

    required_entities.update(
        condition.entity
        for condition in [*table_plan.filters, *table_plan.any_of]
    )

    required_entities.update(
        sort.entity
        for sort in table_plan.sort_by
    )

    query = db.query(base_model)

    # Only one supported relationship currently exists:
    # Case <-> Advocate.
    for entity in sorted(required_entities):
        if entity != base_entity:
            query = apply_relationship_join(
                query,
                base_entity,
                entity,
            )

    selected_columns = [
        get_column(reference.entity, reference.field)
        for reference in table_plan.columns
    ]

    # Include the base primary key internally so duplicate rows caused by
    # relationship joins are removed by record identity, not by projection.
    query = query.with_entities(base_model.id, *selected_columns)

    for condition in table_plan.filters:
        query = query.filter(
            build_filter_expression(condition)
        )

    if table_plan.any_of:
        query = query.filter(or_(*[
            build_filter_expression(condition)
            for condition in table_plan.any_of
        ]))

    for sort in table_plan.sort_by:
        column = get_column(sort.entity, sort.field)

        if sort.direction == "desc":
            query = query.order_by(column.desc())
        else:
            query = query.order_by(column.asc())

    # A one-to-many join can duplicate base records. Including the base
    # primary key in the projection ensures distinctness is by record identity.
    query = query.distinct()

    # Enforce the per-table result bound.
    query = query.limit(min(table_plan.limit, 500))

    records = query.all()

    headers = make_column_headers(table_plan.columns)

    rows = []

    for record in records:
        # record[0] is the internal base primary key and is not displayed.
        rows.append({
            header: format_value(value)
            for header, value in zip(headers, record[1:])
        })

    return SearchResultTable(
        columns=headers,
        rows=rows,
    )


def execute_search_plan(db, plan: SearchPlan):
    results = []

    for table_plan in plan.result_tables:
        result_table = search_table_records(
            db,
            table_plan,
        )

        results.append({
            "title": table_plan.title,
            "table": result_table,
        })

    return results
