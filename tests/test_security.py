from app.security.authentication import authenticate


def test_standalone_credentials_are_always_rejected(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_ENABLE_DEMO_AUTH", "true")
    monkeypatch.setenv("DATABASE_TYPE", "sqlite")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SMART_SEARCH_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SMART_SEARCH_EMPLOYEE_PASSWORD", "secret")
    assert authenticate("admin", "secret") is None
    assert authenticate("employee", "secret") is None


def test_oracle_deployment_rejects_standalone_credentials(monkeypatch):
    monkeypatch.setenv("DATABASE_TYPE", "oracle")
    monkeypatch.setenv("APP_ENV", "development")
    assert authenticate("admin", "anything") is None


def test_production_rejects_standalone_credentials(monkeypatch):
    monkeypatch.setenv("DATABASE_TYPE", "oracle")
    monkeypatch.setenv("APP_ENV", "production")
    assert authenticate("admin", "anything") is None
