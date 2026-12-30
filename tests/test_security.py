from app.security.authentication import authenticate


def test_demo_auth_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("SMART_SEARCH_ENABLE_DEMO_AUTH", raising=False)
    monkeypatch.setenv("DATABASE_TYPE", "sqlite")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SMART_SEARCH_ADMIN_PASSWORD", "secret")
    assert authenticate("admin", "secret") is None


def test_demo_auth_is_disabled_for_oracle(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_ENABLE_DEMO_AUTH", "true")
    monkeypatch.setenv("DATABASE_TYPE", "oracle")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SMART_SEARCH_ADMIN_PASSWORD", "secret")
    assert authenticate("admin", "secret") is None


def test_demo_auth_is_disabled_in_production(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_ENABLE_DEMO_AUTH", "true")
    monkeypatch.setenv("DATABASE_TYPE", "sqlite")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SMART_SEARCH_ADMIN_PASSWORD", "secret")
    assert authenticate("admin", "secret") is None


def test_explicit_local_demo_auth_uses_only_configured_password(monkeypatch):
    monkeypatch.setenv("SMART_SEARCH_ENABLE_DEMO_AUTH", "true")
    monkeypatch.setenv("DATABASE_TYPE", "sqlite")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SMART_SEARCH_ADMIN_PASSWORD", "secret")
    assert authenticate("admin", "secret") == {"username": "admin", "role": "admin"}
    assert authenticate("admin", "admin123") is None
