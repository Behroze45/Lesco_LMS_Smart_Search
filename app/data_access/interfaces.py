"""Contracts for Smart Search data-access implementations."""

from typing import Protocol

from app.search.schemas import SearchPlan


class DataAccess(Protocol):
    """Search-level contract independent of the underlying data source."""

    def execute_search(
        self, plan: SearchPlan, *, offsets: dict[int, int] | None = None
    ) -> list[dict]:
        """Execute a validated plan, optionally paging result tables by index."""
        ...
