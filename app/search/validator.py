
ALLOWED_FILTERS = {
    "case": {
        "case_number", "title", "category", "status",
        "court_name", "advocate_name", "hearing_month"
    },
    "advocate": {
        "name", "enrollment_number"
    },
    "consumer": {
        "reference_number", "consumer_name", "billing_status"
    }
}


ALLOWED_RESPONSE_FIELDS = {
    "case": {
        "case_number", "title", "category", "status",
        "court_name", "filing_date", "next_hearing",
        "advocate_name", "advocate_enrollment", "advocate_contact"
    },
    "advocate": {
        "name", "enrollment_number", "contact"
    },
    "consumer": {
        "reference_number", "consumer_name", "billing_status",
        "outstanding_amount", "meter_reading"
    }
}


def validate_search_intent(intent):

    if intent.entity not in ALLOWED_FILTERS:
        raise ValueError("Unsupported search category")

    # Validate search filters
    cleaned_filters = {}

    for field, value in intent.filters.items():

        if field not in ALLOWED_FILTERS[intent.entity]:
            raise ValueError(f"Unsupported filter: {field}")

        if value is None or str(value).strip() == "":
            continue

        if field == "hearing_month":
            month = int(value)

            if not 1 <= month <= 12:
                raise ValueError("Month must be between 1 and 12")

            cleaned_filters[field] = month
        else:
            cleaned_filters[field] = str(value).strip()

    intent.filters = cleaned_filters

    # Validate requested display fields
    allowed_fields = ALLOWED_RESPONSE_FIELDS[intent.entity]

    for field in intent.response_fields:
        if field not in allowed_fields:
            raise ValueError(f"Unsupported response field: {field}")

    # If no valid fields were selected, show all information
    if intent.response_mode == "selected" and not intent.response_fields:
        intent.response_mode = "all"

    return True
