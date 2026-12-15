"""Database engine and session factory for the configured data source."""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings
from app.database.oracle_metadata import (
    enable_oracle_call_timeout,
    enable_read_only_transactions,
)

connect_args = (
    {"check_same_thread": False}
    if settings.database_url.startswith("sqlite")
    else {}
)

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
)

if settings.database_type == "oracle":
    enable_read_only_transactions(engine)
    enable_oracle_call_timeout(engine, settings.oracle_call_timeout_ms)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db():
    """FastAPI-compatible dependency yielding a short-lived DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
