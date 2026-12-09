"""Separate SQLite stores for expiring chat memory and permanent query audit."""
import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from app.security.input_guard import mask_sensitive_identifiers

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
CHAT_DB = DATA_DIR / "smart_search_chats.db"
AUDIT_DB = DATA_DIR / "smart_search_audit.db"
CHAT_TTL_HOURS = 2


def _connect(path: Path):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_stores():
    with _connect(CHAT_DB) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS chat_sessions (
                session_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                title TEXT NOT NULL,
                transcript TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS ix_chat_user_expiry ON chat_sessions(username, expires_at)")
    with _connect(AUDIT_DB) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS query_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                query_text TEXT NOT NULL,
                submitted_at TEXT NOT NULL
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS ix_audit_time ON query_audit(submitted_at)")


def _now():
    return datetime.now(UTC)


def purge_expired_chats():
    now = _now().isoformat()
    with _connect(CHAT_DB) as db:
        db.execute("DELETE FROM chat_sessions WHERE expires_at <= ?", (now,))


def create_chat(username: str) -> str:
    session_id = uuid4().hex
    now = _now()
    with _connect(CHAT_DB) as db:
        db.execute(
            """INSERT INTO chat_sessions
            (session_id, username, title, transcript, created_at, updated_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (session_id, username, "New chat", "[]", now.isoformat(),
             now.isoformat(), (now + timedelta(hours=CHAT_TTL_HOURS)).isoformat()),
        )
    return session_id


def list_chats(username: str):
    purge_expired_chats()
    with _connect(CHAT_DB) as db:
        rows = db.execute(
            """SELECT session_id, title, updated_at FROM chat_sessions
            WHERE username = ? AND transcript != '[]' ORDER BY updated_at DESC""",
            (username,),
        ).fetchall()
    return [dict(row) for row in rows]


def load_chat(username: str, session_id: str):
    purge_expired_chats()
    with _connect(CHAT_DB) as db:
        row = db.execute(
            """SELECT transcript FROM chat_sessions
            WHERE username = ? AND session_id = ? AND expires_at > ?""",
            (username, session_id, _now().isoformat()),
        ).fetchone()
    return json.loads(row["transcript"]) if row else None


def save_chat(username: str, session_id: str, transcript: list):
    now = _now()
    title = next(
        (item["query"][:48] for item in transcript if item.get("query")),
        "New chat",
    )
    with _connect(CHAT_DB) as db:
        db.execute(
            """UPDATE chat_sessions
            SET title = ?, transcript = ?, updated_at = ?, expires_at = ?
            WHERE username = ? AND session_id = ?""",
            (title, json.dumps(transcript, ensure_ascii=False),
             now.isoformat(), (now + timedelta(hours=CHAT_TTL_HOURS)).isoformat(),
             username, session_id),
        )


def delete_chat(username: str, session_id: str):
    with _connect(CHAT_DB) as db:
        db.execute(
            "DELETE FROM chat_sessions WHERE username = ? AND session_id = ?",
            (username, session_id),
        )


def record_query(username: str, query_text: str):
    # Permanent audit retains intent but never raw personal identifiers.
    safe_query = mask_sensitive_identifiers(query_text).text
    with _connect(AUDIT_DB) as db:
        db.execute(
            "INSERT INTO query_audit(username, query_text, submitted_at) VALUES (?, ?, ?)",
            (username, safe_query, _now().isoformat()),
        )


def recent_audit(limit: int = 500):
    with _connect(AUDIT_DB) as db:
        rows = db.execute(
            """SELECT username, query_text, submitted_at FROM query_audit
            ORDER BY id DESC LIMIT ?""",
            (min(max(limit, 1), 2000),),
        ).fetchall()
    return [dict(row) for row in rows]
