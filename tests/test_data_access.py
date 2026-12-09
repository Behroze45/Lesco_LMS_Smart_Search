from unittest.mock import MagicMock, patch

import pytest

from app.data_access.sqlalchemy_adapter import SQLAlchemyDataAccess


class FakeSession:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def test_session_scope_closes_session_after_success():
    session = FakeSession()
    adapter = SQLAlchemyDataAccess(session_factory=lambda: session)

    with adapter.session_scope() as yielded_session:
        assert yielded_session is session
        assert not session.closed

    assert session.closed


def test_session_scope_closes_session_after_exception():
    session = FakeSession()
    adapter = SQLAlchemyDataAccess(session_factory=lambda: session)

    with (
        pytest.raises(RuntimeError, match="query failed"),
        adapter.session_scope() as yielded_session,
    ):
        assert yielded_session is session
        raise RuntimeError("query failed")

    assert session.closed


def test_execute_search_delegates_to_query_builder_and_closes_session():
    from app.search.schemas import SearchPlan

    session = FakeSession()
    adapter = SQLAlchemyDataAccess(session_factory=lambda: session)
    plan = MagicMock(spec=SearchPlan)
    expected_results = [{"title": "Advocates", "table": MagicMock()}]

    with patch(
        "app.data_access.sqlalchemy_adapter.execute_search_plan",
        return_value=expected_results,
    ) as execute_search_plan:
        results = adapter.execute_search(plan)

    assert results == expected_results
    execute_search_plan.assert_called_once_with(session, plan)
    assert session.closed


def test_sqlalchemy_adapter_refuses_oracle_until_native_adapter_exists(monkeypatch):
    from types import SimpleNamespace

    import app.data_access.sqlalchemy_adapter as adapter_module

    monkeypatch.setattr(
        adapter_module,
        "settings",
        SimpleNamespace(database_type="oracle"),
    )

    with pytest.raises(RuntimeError, match="dedicated LMS Oracle adapter"):
        SQLAlchemyDataAccess()
