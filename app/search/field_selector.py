
def select_response_fields(user_query: str, intent):

    query = user_query.lower()

    selected = []

    def has_any(words):
        return any(word in query for word in words)

    if intent.entity != "case":
        return intent

    # ---------------------------------
    # CASE NUMBER
    # ---------------------------------

    if has_any([
        "case number",
        "case no",
        "case numbers",
        "cases k number",
        "cases ke number",
        "case ka number",
        "case ke number",
        "muqadma number",
        "muqadmay ka number"
    ]):
        selected.append("case_number")

    # ---------------------------------
    # CASE TYPE
    # ---------------------------------

    if has_any([
        "type",
        "category",
        "qism",
        "qisam",
        "case ki type",
        "case ki category"
    ]):
        selected.append("category")

    # ---------------------------------
    # HEARING DATE
    # ---------------------------------

    if has_any([
        "hearing",
        "peshi",
        "agli tareekh",
        "next date"
    ]):
        selected.append("next_hearing")

    # ---------------------------------
    # CASE TITLE
    # ---------------------------------

    if has_any([
        "case title",
        "case name",
        "case subject",
        "muqadmay ka naam"
    ]):
        selected.append("title")

    # ---------------------------------
    # CASE STATUS
    # ---------------------------------

    if has_any([
        "case status",
        "status of cases",
        "pending status"
    ]):
        selected.append("status")

    # ---------------------------------
    # COURT
    # ---------------------------------

    if has_any([
        "court name",
        "court details",
        "which court"
    ]):
        selected.append("court_name")

    # ---------------------------------
    # FILING DATE
    # ---------------------------------

    if has_any([
        "filing date",
        "filed date"
    ]):
        selected.append("filing_date")

    # ---------------------------------
    # ADVOCATE INFORMATION
    # ---------------------------------

    advocate_requested = has_any([
        "advocate",
        "advocates",
        "wakeel",
        "wakeel",
        "lawyer",
        "lawyers"
    ])

    complete_information_requested = has_any([
        "all",
        "complete",
        "full",
        "saari",
        "sari",
        "saray",
        "saare",
        "tamam",
        "poori",
        "puri",
        "tafseel",
        "maloomat",
        "information",
        "infromation",
        "informtion",
        "info",
        "details"
    ])

    if advocate_requested:

        selected.append("advocate_name")

        if complete_information_requested:
            selected.extend([
                "advocate_enrollment",
                "advocate_contact"
            ])

    # ---------------------------------
    # REMOVE DUPLICATE FIELDS
    # ---------------------------------

    selected = list(dict.fromkeys(selected))

    # ---------------------------------
    # FINAL RESPONSE MODE
    # ---------------------------------

    if selected:
        intent.response_mode = "selected"
        intent.response_fields = selected

    return intent
