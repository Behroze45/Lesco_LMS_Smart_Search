"""Contracts for Smart Search data-access implementations."""

from contextlib import AbstractContextManager
from typing import Protocol

from sqlalchemy.orm import Session


class DataAccess(Protocol):
    """Minimal unit-of-work contract used by the search application."""

    def session_scope(self) -> AbstractContextManager[Session]:
        """Return a context manager that always closes its database session."""
        ...
