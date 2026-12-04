"""SQLAlchemy-backed data-access adapter for the current development store."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session

from app.database.connection import SessionLocal


class SQLAlchemyDataAccess:
    def __init__(
        self,
        session_factory: Callable[[], Session] = SessionLocal,
    ) -> None:
        self._session_factory = session_factory

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        session = self._session_factory()
        try:
            yield session
        finally:
            session.close()


data_access = SQLAlchemyDataAccess()


def get_data_access() -> SQLAlchemyDataAccess:
    return data_access
