
from app.search.schemas import SearchPlan

VALUE_MAPPINGS = {
    ("case", "status"): {
        "pending": "Pending",
        "زیر التوا": "Pending",
        "zair e iltawa": "Pending",
        "decided": "Decided",
        "فیصلہ شدہ": "Decided",
        "under review": "Under Review",
        "زیر جائزہ": "Under Review",
    },
    ("case", "category"): {
        "civil": "Civil",
        "دیوانی": "Civil",
        "criminal": "Criminal",
        "فوجداری": "Criminal",
        "service": "Service",
        "سروس": "Service",
    },
    ("consumer", "billing_status"): {
        "paid": "Paid",
        "ادا شدہ": "Paid",
        "unpaid": "Unpaid",
        "غیر ادا شدہ": "Unpaid",
        "overdue": "Overdue",
        "واجب الادا": "Overdue",
    },
}


def normalize_value(entity: str, field: str, value):
    mappings = VALUE_MAPPINGS.get((entity, field))

    if not mappings:
        return value

    if isinstance(value, str):
        normalized = value.strip().casefold()
        return mappings.get(normalized, value)

    if isinstance(value, list):
        return [
            mappings.get(item.strip().casefold(), item)
            if isinstance(item, str)
            else item
            for item in value
        ]

    return value


def normalize_search_plan(plan: SearchPlan) -> SearchPlan:
    for table in plan.result_tables:
        if len(table.filters) + len(table.any_of) > 20:
            raise ValueError(
                "A result table cannot contain more than 20 filter conditions"
            )
        for condition in (*table.filters, *table.any_of):
            condition.value = normalize_value(
                condition.entity,
                condition.field,
                condition.value,
            )

    return plan
