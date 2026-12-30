"""Configured SQLAlchemy data access for Oracle LMS or the isolated development store."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session

from app.core.config import settings
from app.data_access.interfaces import DataAccess
from app.data_access.oracle_adapter import OracleReadOnlyDataAccess
from app.database.connection import SessionLocal, engine
from app.search.query_builder import execute_search_plan
from app.search.schemas import SearchPlan


class SQLAlchemyDataAccess:
    def __init__(
        self,
        session_factory: Callable[[], Session] = SessionLocal,
    ) -> None:
        if settings.database_type == "oracle" and engine.dialect.name != "oracle":
            raise RuntimeError(
                "Oracle mode requires the dedicated LMS Oracle adapter and an Oracle engine."
            )
        self._oracle_adapter = (
            OracleReadOnlyDataAccess(engine, schema=getattr(settings, "oracle_schema", None))
            if settings.database_type == "oracle"
            else None
        )
        self._session_factory = session_factory

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        """Manage one short-lived SQLAlchemy session."""
        session = self._session_factory()
        try:
            yield session
        finally:
            session.close()

    def execute_search(
        self, plan: SearchPlan, *, offsets: dict[int, int] | None = None
    ) -> list[dict]:
        """Execute a validated plan with server-side offsets per result table."""
        if self._oracle_adapter is not None:
            return self._oracle_adapter.execute_search_plan(plan, offsets=offsets)
        with self.session_scope() as session:
            if offsets is None:
                return execute_search_plan(session, plan)
            return execute_search_plan(session, plan, offsets=offsets)


data_access: DataAccess = SQLAlchemyDataAccess()


def get_data_access() -> DataAccess:
    """Return the configured data-access implementation."""
    return data_access
