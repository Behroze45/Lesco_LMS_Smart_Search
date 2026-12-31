"""Server-side result-table page retrieval for the Streamlit UI."""

from app.search.schemas import SearchPlan

# Keep the UI paging boundary aligned with the Oracle adapter.
MAX_RESULT_OFFSET = 100_000
PAGE_LOAD_ERROR_MESSAGE = (
    "Additional records could not be loaded. Please retry the search."
)


def fetch_result_table_page(data_access, plan: SearchPlan, table_index: int, offset: int):
    """Fetch one additional page for a single already-validated result table."""
    if isinstance(table_index, bool) or not isinstance(table_index, int):
        raise TypeError("Result-table index must be an integer.")
    if not 0 <= table_index < len(plan.result_tables):
        raise ValueError("Result-table index is outside the search plan.")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("Page offset must be a non-negative integer.")
    if offset > MAX_RESULT_OFFSET:
        raise ValueError(
            f"Page offset exceeds the maximum supported offset ({MAX_RESULT_OFFSET})."
        )

    page_plan = plan.model_copy(
        update={"result_tables": [plan.result_tables[table_index]]}
    )
    results = data_access.execute_search(page_plan, offsets={0: offset})
    if len(results) != 1:
        raise ValueError("Page query returned an unexpected result-table count.")
    return results[0]
