"""Server-side result-table page retrieval for the Streamlit UI."""

from app.search.schemas import SearchPlan


def fetch_result_table_page(data_access, plan: SearchPlan, table_index: int, offset: int):
    """Fetch one additional page for a single already-validated result table."""
    if isinstance(table_index, bool) or not isinstance(table_index, int):
        raise ValueError("Result-table index must be an integer.")
    if not 0 <= table_index < len(plan.result_tables):
        raise ValueError("Result-table index is outside the search plan.")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("Page offset must be a non-negative integer.")

    page_plan = plan.model_copy(
        update={"result_tables": [plan.result_tables[table_index]]}
    )
    results = data_access.execute_search(page_plan, offsets={0: offset})
    if len(results) != 1:
        raise ValueError("Page query returned an unexpected result-table count.")
    return results[0]
