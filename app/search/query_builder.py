
from datetime import date

from sqlalchemy import and_, or_

from app.database.models import Advocate, Case, Consumer
from app.search.schemas import SearchResultTable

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


def get_model(entity):
    if entity not in ENTITY_MODELS:
        raise ValueError(f"Unsupported entity: {entity}")

    return ENTITY_MODELS[entity]


def get_column(entity, field):
    model = get_model(entity)

    if not hasattr(model, field):
        raise ValueError(f"Unknown field: {entity}.{field}")

    return getattr(model, field)


def entity_field_type(entity, field):
    if (entity, field) in TEXT_FIELDS:
        return "text"

    if (entity, field) in DATE_FIELDS:
        return "date"

    return "other"


def apply_relationship_join(query, base_entity, target_entity):
    if base_entity == target_entity:
        return query

    if {base_entity, target_entity} == {"case", "advocate"}:
        if base_entity == "case":
            return query.outerjoin(Case.advocate)

        return query.outerjoin(Advocate.cases)

    raise ValueError(
        f"Unsupported relationship: {base_entity} -> {target_entity}"
    )


def convert_filter_value(entity, field, value):
    if (entity, field) in DATE_FIELDS and isinstance(value, str):
        return date.fromisoformat(value)

    return value


def build_filter_expression(condition):
    column = get_column(condition.entity, condition.field)

    operator = condition.operator
    value = condition.value

    field_type = entity_field_type(
        condition.entity,
        condition.field
    )

    # Empty and non-empty checks
    if operator in {"is_empty", "is_not_empty"}:

        if field_type == "text":
            if operator == "is_empty":
                return or_(
                    column.is_(None),
                    column == ""
                )

            return and_(
                column.is_not(None),
                column != ""
            )

        if operator == "is_empty":
            return column.is_(None)

        return column.is_not(None)

    # IN operator
    if operator == "in":
        values = [
            convert_filter_value(
                condition.entity,
                condition.field,
                item
            )
            for item in value
        ]

        return column.in_(values)

    value = convert_filter_value(
        condition.entity,
        condition.field,
        value
    )

    # Text comparisons
    if field_type == "text":

        if operator == "equals":
            return column.ilike(value)

        if operator == "not_equals":
            return ~column.ilike(value)

        if operator == "contains":
            return column.ilike(f"%{value}%")

        if operator == "starts_with":
            return column.ilike(f"{value}%")

    # General comparisons
    if operator == "equals":
        return column == value

    if operator == "not_equals":
        return column != value

    if operator == "greater_than":
        return column > value

    if operator == "less_than":
        return column < value

    if operator == "greater_or_equal":
        return column >= value

    if operator == "less_or_equal":
        return column <= value

    raise ValueError(f"Unsupported operator: {operator}")



FIELD_LABELS = {
    ("case", "case_number"): "Case Number",
    ("case", "title"): "Case Title",
    ("case", "category"): "Case Category",
    ("case", "status"): "Case Status",
    ("case", "court_name"): "Court Name",
    ("case", "filing_date"): "Filing Date",
    ("case", "next_hearing"): "Next Hearing",

    ("advocate", "name"): "Advocate Name",
    ("advocate", "enrollment_number"): "Enrollment Number",
    ("advocate", "contact"): "Advocate Contact",

    ("consumer", "reference_number"): "Reference Number",
    ("consumer", "consumer_name"): "Consumer Name",
    ("consumer", "billing_status"): "Billing Status",
    ("consumer", "outstanding_amount"): "Outstanding Amount",
    ("consumer", "meter_reading"): "Meter Reading",
}


def make_column_headers(columns):
    return [
        FIELD_LABELS.get(
            (column.entity, column.field),
            column.field.replace("_", " ").title(),
        )
        for column in columns
    ]



def search_table_records(db, plan, table_plan):
    """Execute one result table query."""

    base_entity = table_plan.base_entity

    required_entities = {base_entity}

    required_entities.update(
        column.entity
        for column in table_plan.columns
    )

    required_entities.update(
        condition.entity
        for condition in plan.filters
    )

    required_entities.update(
        sort.entity
        for sort in plan.sort_by
    )

    model = get_model(base_entity)

    selected_columns = [
        get_column(column.entity, column.field)
        for column in table_plan.columns
    ]

    query = db.query(*selected_columns).select_from(model)

    # Add required relationships
    for entity in required_entities:
        if entity != base_entity:
            query = apply_relationship_join(
                query,
                base_entity,
                entity
            )

    # Apply filters
    for condition in plan.filters:
        expression = build_filter_expression(condition)
        query = query.filter(expression)

    # Apply sorting
    for sort in plan.sort_by:
        column = get_column(sort.entity, sort.field)

        if sort.direction == "desc":
            query = query.order_by(column.desc())
        else:
            query = query.order_by(column.asc())

    # Remove duplicate result rows and apply limit
    query = query.distinct().limit(plan.limit)

    raw_rows = query.all()

    headers = make_column_headers(table_plan.columns)

    rows = []

    for raw_row in raw_rows:
        row = {}

        for index, value in enumerate(raw_row):
            row[headers[index]] = (
                "" if value is None else str(value)
            )

        rows.append(row)

    return SearchResultTable(
        columns=headers,
        rows=rows
    )


def execute_search_plan(db, plan):
    """Execute all result tables in the search plan."""

    results = []

    for table_plan in plan.result_tables:
        result_table = search_table_records(
            db,
            plan,
            table_plan
        )

        results.append({
            "title": table_plan.title,
            "table": result_table
        })

    return results
