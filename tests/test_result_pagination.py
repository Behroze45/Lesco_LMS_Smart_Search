from types import SimpleNamespace

import pytest

from app.search.schemas import (
    FieldReference,
    ResultTablePlan,
    SearchPlan,
    SearchResultTable,
)
from app.ui.result_pagination import fetch_result_table_page


def _plan():
    return SearchPlan(
        operation="search",
        result_tables=[
            ResultTablePlan(
                title="Cases",
                base_entity="case",
                columns=[FieldReference(entity="case", field="case_number")],
                limit=25,
            ),
            ResultTablePlan(
                title="Advocates",
                base_entity="advocate",
                columns=[FieldReference(entity="advocate", field="name")],
                limit=10,
            ),
        ],
        explanation="Test pagination",
    )


def test_fetch_result_table_page_executes_only_selected_table_at_requested_offset():
    class FakeDataAccess:
        def __init__(self):
            self.calls = []

        def execute_search(self, plan, *, offsets=None):
            self.calls.append((plan, offsets))
            return [{
                "title": plan.result_tables[0].title,
                "table": SearchResultTable(
                    columns=["Case Number"],
                    rows=[{"Case Number": "CASE-026"}],
                ),
            }]

    access = FakeDataAccess()
    result = fetch_result_table_page(access, _plan(), 0, 25)

    assert result["title"] == "Cases"
    assert result["table"].rows == [{"Case Number": "CASE-026"}]
    assert len(access.calls) == 1
    page_plan, offsets = access.calls[0]
    assert len(page_plan.result_tables) == 1
    assert page_plan.result_tables[0].title == "Cases"
    assert offsets == {0: 25}


@pytest.mark.parametrize(
    ("table_index", "offset", "message"),
    [
        (2, 0, "outside"),
        (-1, 0, "outside"),
        (True, 0, "integer"),
        (0, -1, "non-negative"),
        (0, True, "non-negative"),
    ],
)
def test_fetch_result_table_page_rejects_invalid_page_coordinates(
    table_index, offset, message
):
    error_type = TypeError if message == "integer" else ValueError
    with pytest.raises(error_type, match=message):
        fetch_result_table_page(SimpleNamespace(), _plan(), table_index, offset)



def test_fetch_result_table_page_rejects_offsets_beyond_oracle_limit():
    from app.ui.result_pagination import MAX_RESULT_OFFSET

    class NoQueryDataAccess:
        def execute_search(self, *args, **kwargs):
            raise AssertionError("Out-of-range page must not reach the data layer.")

    with pytest.raises(ValueError, match="maximum supported offset"):
        fetch_result_table_page(
            NoQueryDataAccess(), _plan(), 0, MAX_RESULT_OFFSET + 1
        )



def test_page_load_error_message_does_not_expose_database_details():
    from app.ui.result_pagination import PAGE_LOAD_ERROR_MESSAGE

    assert "ORA-" not in PAGE_LOAD_ERROR_MESSAGE
    assert "SQL" not in PAGE_LOAD_ERROR_MESSAGE
    assert PAGE_LOAD_ERROR_MESSAGE == (
        "Additional records could not be loaded. Please retry the search."
    )
