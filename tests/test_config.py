from app.core.config import Settings


def test_sqlite_is_rejected_for_development_runtime(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_TYPE", "sqlite")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")

    try:
        Settings.from_env()
    except ValueError as error:
        assert "requires Oracle" in str(error)
    else:
        raise AssertionError("SQLite must not be accepted by application runtime")


def test_sqlite_is_rejected_for_production_runtime(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_TYPE", "sqlite")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")

    try:
        Settings.from_env()
    except ValueError as error:
        assert "requires Oracle" in str(error)
    else:
        raise AssertionError("SQLite must not be accepted in production")


def test_sqlite_is_allowed_only_for_test_runtime(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_TYPE", "sqlite")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")

    settings = Settings.from_env()

    assert settings.database_type == "sqlite"
    assert settings.database_url == "sqlite:///:memory:"


def test_oracle_is_the_default_application_database(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_TYPE", "oracle")
    monkeypatch.setenv("DATABASE_URL", "oracle+oracledb://user:pass@localhost:1521/?service_name=TEST")

    settings = Settings.from_env()

    assert settings.database_type == "oracle"
    assert settings.database_url.startswith("oracle+oracledb://")
