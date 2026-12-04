"""Application-level registry for the configured data-access implementation.

The search layer depends only on the DataAccess contract. A composition root
(CLI, web application, or tests) supplies the concrete implementation.
"""

from app.data_access.interfaces import DataAccess

_data_access: DataAccess | None = None


def configure_data_access(adapter: DataAccess) -> None:
    """Register the adapter selected by the application composition root."""
    global _data_access
    _data_access = adapter


def get_data_access() -> DataAccess:
    """Return the configured adapter without importing an implementation."""
    if _data_access is None:
        raise RuntimeError(
            "No data-access adapter is configured. "
            "Configure one in the application entry point before searching."
        )
    return _data_access
