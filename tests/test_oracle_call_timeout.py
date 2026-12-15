from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine

from app.database.oracle_metadata import enable_oracle_call_timeout


def _oracle_engine():
    return create_engine(
        "oracle+oracledb://user:password@localhost/?service_name=FREE",
        creator=lambda: object(),
    )


def test_oracle_call_timeout_is_applied_to_new_dbapi_connections():
    engine = _oracle_engine()
    try:
        enable_oracle_call_timeout(engine, 25_000)
        connection = SimpleNamespace(call_timeout=0)

        engine.dispatch.checkout(connection, None, None)

        assert connection.call_timeout == 25_000
    finally:
        engine.dispose()


def test_oracle_call_timeout_registration_is_idempotent_for_same_value():
    engine = _oracle_engine()
    try:
        enable_oracle_call_timeout(engine, 10_000)
        enable_oracle_call_timeout(engine, 10_000)
        connection = SimpleNamespace(call_timeout=0)

        engine.dispatch.connect(connection, None)

        assert connection.call_timeout == 10_000
    finally:
        engine.dispose()


@pytest.mark.parametrize("timeout_ms", [0, -1, 120_001, True, 1.5])
def test_oracle_call_timeout_rejects_invalid_values(timeout_ms):
    engine = _oracle_engine()
    try:
        with pytest.raises((TypeError, ValueError)):
            enable_oracle_call_timeout(engine, timeout_ms)
    finally:
        engine.dispose()


def test_oracle_call_timeout_rejects_non_oracle_engine():
    engine = create_engine("sqlite://")
    try:
        with pytest.raises(ValueError, match="Oracle SQLAlchemy engine"):
            enable_oracle_call_timeout(engine, 1_000)
    finally:
        engine.dispose()
