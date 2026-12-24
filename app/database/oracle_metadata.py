"""Oracle engine safety hooks and read-only schema introspection.

This module deliberately discovers metadata only. It does not reflect tables
into the application's query models or make unreviewed columns searchable.
"""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine, event, inspect


@dataclass(frozen=True, slots=True)
class OracleColumn:
    name: str
    data_type: str
    nullable: bool


@dataclass(frozen=True, slots=True)
class OracleTable:
    name: str
    columns: tuple[OracleColumn, ...]
    primary_key: tuple[str, ...]
    foreign_keys: tuple[tuple[str, str, tuple[str, ...], tuple[str, ...]], ...]


def resolve_oracle_table_name(
    requested_name: str, available_names: tuple[str, ...] | list[str]
) -> str | None:
    """Resolve a registry table name to SQLAlchemy's reflected Oracle name.

    Oracle's dialect lowercases unquoted identifiers during reflection.
    Exact names take precedence; ambiguous case-folded matches fail closed.
    """
    exact = [name for name in available_names if name == requested_name]
    if exact:
        return exact[0]

    normalized = [
        name for name in available_names
        if name == name.lower()
        and name.casefold() == requested_name.casefold()
    ]
    if requested_name == requested_name.upper():
        return normalized[0] if len(normalized) == 1 else None

    folded = [
        name for name in available_names
        if name.casefold() == requested_name.casefold()
    ]
    if len(folded) == 1 and len(normalized) == 1:
        return normalized[0]
    return None


def enable_read_only_transactions(engine: Engine) -> None:
    """Make every Oracle transaction read-only before its first statement.

    The database account should ALSO be granted SELECT-only privileges. This
    transaction guard is defence in depth, not a substitute for DB grants.
    """
    if engine.dialect.name != "oracle":
        raise ValueError("Read-only Oracle mode requires an Oracle SQLAlchemy engine.")

    if getattr(engine, "_oracle_read_only_listener_registered", False):
        return

    @event.listens_for(engine, "begin")
    def _set_transaction_read_only(connection: Any) -> None:
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")

    engine._oracle_read_only_listener_registered = True


def enable_oracle_call_timeout(engine: Engine, timeout_ms: int) -> None:
    """Apply python-oracledb's per-round-trip timeout to pooled connections.

    This is not a wall-clock limit for an entire multi-round-trip query. The
    database-side SELECT-only grants and read-only transaction guard remain
    required independently.
    """
    if engine.dialect.name != "oracle":
        raise ValueError("Oracle call timeout requires an Oracle SQLAlchemy engine.")
    if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int):
        raise TypeError(
            "Oracle call timeout must be an integer number of milliseconds."
        )
    if not 1 <= timeout_ms <= 120_000:
        raise ValueError("Oracle call timeout must be between 1 and 120000 ms.")

    configured = getattr(engine, "_oracle_call_timeout_ms", None)
    if configured is not None:
        if configured != timeout_ms:
            raise ValueError("Oracle engine already has a different call timeout.")
        return

    @event.listens_for(engine.pool, "checkout")
    def _set_call_timeout(
        dbapi_connection: Any, _connection_record: Any, _connection_proxy: Any
    ) -> None:
        dbapi_connection.call_timeout = timeout_ms

    engine._oracle_call_timeout_ms = timeout_ms


def inspect_oracle_schema(
    engine: Engine,
    schema: str | None = None,
    table_names: tuple[str, ...] | None = None,
) -> tuple[OracleTable, ...]:
    """Return selected Oracle table/column/key metadata without reading rows."""
    if engine.dialect.name != "oracle":
        raise ValueError("Schema inspection requires an Oracle SQLAlchemy engine.")

    inspector = inspect(engine)
    available_names = tuple(inspector.get_table_names(schema=schema))
    if table_names is None:
        selected_names = sorted(available_names)
    else:
        selected_names = sorted({
            resolved
            for requested_name in table_names
            if (
                resolved := resolve_oracle_table_name(
                    requested_name, available_names
                )
            ) is not None
        })
    discovered: list[OracleTable] = []

    for table_name in selected_names:
        columns = tuple(
            OracleColumn(
                name=column["name"],
                data_type=str(column["type"]),
                nullable=bool(column.get("nullable", True)),
            )
            for column in inspector.get_columns(table_name, schema=schema)
        )
        primary_key = tuple(
            inspector.get_pk_constraint(table_name, schema=schema).get(
                "constrained_columns"
            ) or ()
        )
        foreign_keys = tuple(
            (
                str(item.get("name") or ""),
                str(item.get("referred_table") or ""),
                tuple(item.get("constrained_columns") or ()),
                tuple(item.get("referred_columns") or ()),
            )
            for item in inspector.get_foreign_keys(table_name, schema=schema)
        )
        discovered.append(
            OracleTable(
                name=table_name,
                columns=columns,
                primary_key=primary_key,
                foreign_keys=foreign_keys,
            )
        )

    return tuple(discovered)


__all__ = [
    "OracleColumn",
    "OracleTable",
    "enable_oracle_call_timeout",
    "enable_read_only_transactions",
    "inspect_oracle_schema",
    "resolve_oracle_table_name",
]
