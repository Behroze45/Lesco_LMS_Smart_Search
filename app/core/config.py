"""Typed application configuration loaded from environment variables."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv
from sqlalchemy.engine import URL


@dataclass(frozen=True, slots=True)
class Settings:
    app_env: str
    database_type: str
    database_url: str
    oracle_schema: str | None
    ollama_url: str
    ollama_model: str
    llm_provider: str
    groq_api_key: str
    groq_base_url: str
    groq_model: str
    query_default_limit: int
    query_max_limit: int
    query_max_tables: int
    oracle_call_timeout_ms: int

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        app_env = os.getenv("APP_ENV", "development").strip().lower()
        database_type = os.getenv("DATABASE_TYPE", "oracle").strip().lower()
        database_url = os.getenv("DATABASE_URL", "").strip()
        llm_provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()

        if database_type != "oracle" and not (
            database_type == "sqlite" and app_env == "test"
        ):
            raise ValueError(
                "Application runtime requires Oracle; SQLite is permitted only "
                "for isolated tests with APP_ENV=test."
            )
        if llm_provider not in {"ollama", "groq"}:
            raise ValueError("LLM_PROVIDER must be either 'ollama' or 'groq'.")

        if database_type == "oracle" and not database_url:
            database_url = _build_oracle_url_from_env()

        default_limit = _positive_int("QUERY_DEFAULT_LIMIT", 100)
        max_limit = _positive_int("QUERY_MAX_LIMIT", 500)
        max_tables = _positive_int("QUERY_MAX_TABLES", 5)
        oracle_call_timeout_ms = _positive_int("ORACLE_CALL_TIMEOUT_MS", 30_000)

        if max_limit > 500:
            raise ValueError("QUERY_MAX_LIMIT cannot exceed the hard ceiling of 500.")
        if max_tables > 5:
            raise ValueError("QUERY_MAX_TABLES cannot exceed the hard ceiling of 5.")
        if default_limit > max_limit:
            raise ValueError("QUERY_DEFAULT_LIMIT cannot exceed QUERY_MAX_LIMIT.")
        if oracle_call_timeout_ms > 120_000:
            raise ValueError(
                "ORACLE_CALL_TIMEOUT_MS cannot exceed the hard ceiling of 120000."
            )

        return cls(
            app_env=app_env,
            database_type=database_type,
            database_url=database_url or (
                "sqlite:///:memory:" if app_env == "test" else ""
            ),
            oracle_schema=os.getenv("ORACLE_SCHEMA", "").strip() or None,
            ollama_url=os.getenv(
                "OLLAMA_URL", "http://localhost:11434/api/chat"
            ).strip(),
            ollama_model=os.getenv("OLLAMA_MODEL", "qwen3.5:4b").strip(),
            llm_provider=llm_provider,
            groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
            groq_base_url=os.getenv(
                "GROQ_BASE_URL", "https://api.groq.com/openai/v1"
            ).strip().rstrip("/"),
            groq_model=os.getenv(
                "GROQ_MODEL", "qwen/qwen3.8-27b"
            ).strip(),
            query_default_limit=default_limit,
            query_max_limit=max_limit,
            query_max_tables=max_tables,
            oracle_call_timeout_ms=oracle_call_timeout_ms,
        )


def _build_oracle_url_from_env() -> str:
    """Build an Oracle URL without requiring credentials in DATABASE_URL."""
    username = os.getenv("ORACLE_USER", "").strip()
    password = os.getenv("ORACLE_PASSWORD", "")
    host = os.getenv("ORACLE_HOST", "").strip()
    port = _positive_int("ORACLE_PORT", 1521)
    service_name = os.getenv("ORACLE_SERVICE_NAME", "").strip()
    sid = os.getenv("ORACLE_SID", "").strip()

    if not all((username, password, host)):
        raise ValueError(
            "Set ORACLE_USER, ORACLE_PASSWORD and ORACLE_HOST, or provide "
            "DATABASE_URL when DATABASE_TYPE=oracle."
        )
    if bool(service_name) == bool(sid):
        raise ValueError(
            "Set exactly one of ORACLE_SERVICE_NAME or ORACLE_SID for Oracle."
        )

    # SQLAlchemy expects an Oracle SID in the URL path (/SID). The
    # ``sid=`` query parameter is not the dialect's SID URL form and can be
    # interpreted as a TNS alias, causing DPY-4027.
    return URL.create(
        "oracle+oracledb",
        username=username,
        password=password,
        host=host,
        port=port,
        database=sid or None,
        query={"service_name": service_name} if service_name else {},
    ).render_as_string(hide_password=False)


def _positive_int(name: str, default: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None or not raw_value.strip():
        return default
    try:
        value = int(raw_value)
    except ValueError:
        raise ValueError(f"{name} must be a positive integer.") from None
    if value < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return value


settings = Settings.from_env()
