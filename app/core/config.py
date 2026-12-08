"""Typed application configuration loaded from environment variables."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True, slots=True)
class Settings:
    app_env: str
    database_type: str
    database_url: str
    ollama_url: str
    ollama_model: str
    llm_provider: str
    groq_api_key: str
    groq_base_url: str
    groq_model: str
    query_default_limit: int
    query_max_limit: int
    query_max_tables: int

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        database_type = os.getenv("DATABASE_TYPE", "sqlite").strip().lower()
        database_url = os.getenv("DATABASE_URL", "").strip()
        llm_provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()

        if database_type not in {"sqlite", "oracle"}:
            raise ValueError("DATABASE_TYPE must be either 'sqlite' or 'oracle'.")
        if llm_provider not in {"ollama", "groq"}:
            raise ValueError("LLM_PROVIDER must be either 'ollama' or 'groq'.")

        if database_type == "oracle" and not database_url:
            raise ValueError(
                "DATABASE_URL is required when DATABASE_TYPE=oracle. "
                "Use an approved read-only Oracle connection URL."
            )

        default_limit = _positive_int("QUERY_DEFAULT_LIMIT", 100)
        max_limit = _positive_int("QUERY_MAX_LIMIT", 500)
        max_tables = _positive_int("QUERY_MAX_TABLES", 5)

        if max_limit > 500:
            raise ValueError("QUERY_MAX_LIMIT cannot exceed the hard ceiling of 500.")
        if max_tables > 5:
            raise ValueError("QUERY_MAX_TABLES cannot exceed the hard ceiling of 5.")
        if default_limit > max_limit:
            raise ValueError("QUERY_DEFAULT_LIMIT cannot exceed QUERY_MAX_LIMIT.")

        return cls(
            app_env=os.getenv("APP_ENV", "development").strip().lower(),
            database_type=database_type,
            database_url=database_url or "sqlite:///./data/lesco_smart_search.db",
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
        )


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
