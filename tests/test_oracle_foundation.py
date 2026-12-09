from types import SimpleNamespace

import pytest
from sqlalchemy.engine import make_url

from app.core.config import _build_oracle_url_from_env
from app.database import oracle_metadata


def test_oracle_url_supports_sid_and_escapes_credentials(monkeypatch):
    monkeypatch.setenv("ORACLE_USER", "LMS")
    monkeypatch.setenv("ORACLE_PASSWORD", "p@ss/word")
    monkeypatch.setenv("ORACLE_HOST", "192.168.0.185")
    monkeypatch.setenv("ORACLE_PORT", "1521")
    monkeypatch.setenv("ORACLE_SID", "CPDB")
    monkeypatch.delenv("ORACLE_SERVICE_NAME", raising=False)

    url = make_url(_build_oracle_url_from_env())

    assert url.drivername == "oracle+oracledb"
    assert url.username == "LMS"
    assert url.password == "p@ss/word"
    assert url.host == "192.168.0.185"
    assert url.port == 1521
    assert url.database == "CPDB"
    assert url.query == {}


def test_oracle_url_requires_exactly_one_connect_identifier(monkeypatch):
    monkeypatch.setenv("ORACLE_USER", "LMS")
    monkeypatch.setenv("ORACLE_PASSWORD", "secret")
    monkeypatch.setenv("ORACLE_HOST", "localhost")
    monkeypatch.setenv("ORACLE_SID", "CPDB")
    monkeypatch.setenv("ORACLE_SERVICE_NAME", "LMSDB")

    with pytest.raises(ValueError, match="exactly one"):
        _build_oracle_url_from_env()


def test_schema_inspection_preserves_quoted_table_and_column_names(monkeypatch):
    class FakeInspector:
        def get_table_names(self, schema=None):
            assert schema == "LMS"
            return ["AdvocateInformation", "Cases"]

        def get_columns(self, table_name, schema=None):
            if table_name == "Cases":
                return [{"name": "CaseId", "type": "NUMBER", "nullable": False}]
            return [{"name": "AdvocateName", "type": "VARCHAR2(100)", "nullable": True}]

        def get_pk_constraint(self, table_name, schema=None):
            return {"constrained_columns": ["CaseId" if table_name == "Cases" else "AdvocateId"]}

        def get_foreign_keys(self, table_name, schema=None):
            if table_name == "Cases":
                return [{
                    "name": "FK_CASE_ADV",
                    "referred_table": "AdvocateInformation",
                    "constrained_columns": ["AdvocateId"],
                    "referred_columns": ["AdvocateId"],
                }]
            return []

    monkeypatch.setattr(oracle_metadata, "inspect", lambda engine: FakeInspector())
    engine = SimpleNamespace(dialect=SimpleNamespace(name="oracle"))

    tables = oracle_metadata.inspect_oracle_schema(engine, schema="LMS")

    assert [table.name for table in tables] == ["AdvocateInformation", "Cases"]
    cases = tables[1]
    assert cases.columns[0].name == "CaseId"
    assert cases.primary_key == ("CaseId",)
    assert cases.foreign_keys == (
        ("FK_CASE_ADV", "AdvocateInformation", ("AdvocateId",), ("AdvocateId",)),
    )


def test_synthetic_seed_refuses_oracle_before_creating_tables(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    import app.database.seed as seed_module

    monkeypatch.setattr(
        seed_module,
        "settings",
        SimpleNamespace(database_type="oracle"),
    )
    create_all = Mock()
    monkeypatch.setattr(seed_module.Base.metadata, "create_all", create_all)

    with pytest.raises(RuntimeError, match="restricted to SQLite"):
        seed_module.create_database()

    create_all.assert_not_called()


def test_schema_inspection_can_limit_metadata_to_selected_tables(monkeypatch):
    inspected = []

    class FakeInspector:
        def get_table_names(self, schema=None):
            return ["AdvocateInformation", "Cases", "CaseProceeding"]

        def get_columns(self, table_name, schema=None):
            inspected.append(table_name)
            return []

        def get_pk_constraint(self, table_name, schema=None):
            return {"constrained_columns": []}

        def get_foreign_keys(self, table_name, schema=None):
            return []

    monkeypatch.setattr(oracle_metadata, "inspect", lambda engine: FakeInspector())
    engine = SimpleNamespace(dialect=SimpleNamespace(name="oracle"))

    tables = oracle_metadata.inspect_oracle_schema(
        engine,
        table_names=("Cases", "CaseProceeding"),
    )

    assert [table.name for table in tables] == ["CaseProceeding", "Cases"]
    assert inspected == ["CaseProceeding", "Cases"]


def test_oracle_read_only_guard_registers_read_only_transaction_once(monkeypatch):
    from unittest.mock import Mock

    registered = []

    def fake_listens_for(engine, event_name):
        assert event_name == "begin"

        def decorator(callback):
            registered.append(callback)
            return callback

        return decorator

    monkeypatch.setattr(oracle_metadata.event, "listens_for", fake_listens_for)
    engine = SimpleNamespace(
        dialect=SimpleNamespace(name="oracle"),
        _oracle_read_only_listener_registered=False,
    )

    oracle_metadata.enable_read_only_transactions(engine)
    oracle_metadata.enable_read_only_transactions(engine)

    assert len(registered) == 1
    connection = Mock()
    registered[0](connection)
    connection.exec_driver_sql.assert_called_once_with(
        "SET TRANSACTION READ ONLY"
    )

