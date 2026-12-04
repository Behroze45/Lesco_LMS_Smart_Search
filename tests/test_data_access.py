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
