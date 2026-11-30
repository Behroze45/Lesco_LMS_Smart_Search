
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
    """Convert recognized multilingual values to database values."""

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
    """Normalize categorical filter values in a search plan."""

    for condition in plan.filters:
        condition.value = normalize_value(
            condition.entity,
            condition.field,
            condition.value,
        )

    return plan
