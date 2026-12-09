"""SQLAlchemy-backed data-access adapter for the current development store."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session

from app.core.config import settings
from app.data_access.interfaces import DataAccess
from app.database.connection import SessionLocal
from app.search.query_builder import execute_search_plan
from app.database.connection import engine
from app.data_access.oracle_adapter import OracleReadOnlyDataAccess
from app.search.schemas import SearchPlan


class SQLAlchemyDataAccess:
    def __init__(
        self,
        session_factory: Callable[[], Session] = SessionLocal,
    ) -> None:
        self._oracle_adapter = (
            OracleReadOnlyDataAccess(engine, schema=settings.oracle_schema)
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

    def execute_search(self, plan: SearchPlan) -> list[dict]:
        """Execute a validated search plan using the SQLAlchemy query builder."""
        if self._oracle_adapter is not None:
            return self._oracle_adapter.execute_search_plan(plan)
        with self.session_scope() as session:
            return execute_search_plan(session, plan)


data_access: DataAccess = SQLAlchemyDataAccess()


def get_data_access() -> DataAccess:
    """Return the configured data-access implementation."""
    return data_access
