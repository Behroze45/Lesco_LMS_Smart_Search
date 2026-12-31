"""Bounded, process-local chat memory and query audit.

No application records or conversation history are written to local SQLite.
Chat history expires two hours after the latest activity and is lost when the
application process restarts. A durable audit store must be supplied by the
trusted LMS/BSS deployment rather than silently creating a local database.
"""

import json
from collections import deque
from datetime import UTC, datetime, timedelta
from threading import RLock
from uuid import uuid4

from app.security.input_guard import mask_sensitive_identifiers

CHAT_TTL_HOURS = 2
MAX_CHAT_SESSIONS = 200
MAX_CHAT_TRANSCRIPT_BYTES = 8 * 1024 * 1024
MAX_AUDIT_RECORDS = 2_000

_lock = RLock()
_chats: dict[str, dict] = {}
_audit: deque[dict] = deque(maxlen=MAX_AUDIT_RECORDS)


def _now() -> datetime:
    return datetime.now(UTC)


def _purge_expired_chats_locked(now: datetime) -> None:
    expired = [
        session_id
        for session_id, chat in _chats.items()
        if chat["expires_at"] <= now
    ]
    for session_id in expired:
        del _chats[session_id]


def initialize_stores() -> None:
    """Retain the UI's initialization hook without creating persistent stores."""
    purge_expired_chats()


def purge_expired_chats() -> None:
    now = _now()
    with _lock:
        _purge_expired_chats_locked(now)


def create_chat(username: str) -> str:
    if not isinstance(username, str) or not username.strip():
        raise ValueError("A valid authenticated username is required.")
    now = _now()
    with _lock:
        _purge_expired_chats_locked(now)
        while len(_chats) >= MAX_CHAT_SESSIONS:
            oldest = min(_chats, key=lambda key: _chats[key]["updated_at"])
            del _chats[oldest]
        session_id = uuid4().hex
        _chats[session_id] = {
            "username": username,
            "title": "New chat",
            "transcript": "[]",
            "created_at": now,
            "updated_at": now,
            "expires_at": now + timedelta(hours=CHAT_TTL_HOURS),
        }
    return session_id


def list_chats(username: str) -> list[dict]:
    now = _now()
    with _lock:
        _purge_expired_chats_locked(now)
        chats = [
            {
                "session_id": session_id,
                "title": chat["title"],
                "updated_at": chat["updated_at"].isoformat(),
            }
            for session_id, chat in _chats.items()
            if chat["username"] == username and chat["transcript"] != "[]"
        ]
    return sorted(chats, key=lambda item: item["updated_at"], reverse=True)


def load_chat(username: str, session_id: str | None) -> list | None:
    if not session_id:
        return None
    now = _now()
    with _lock:
        _purge_expired_chats_locked(now)
        chat = _chats.get(session_id)
        if chat is None or chat["username"] != username:
            return None
        chat["updated_at"] = now
        chat["expires_at"] = now + timedelta(hours=CHAT_TTL_HOURS)
        serialized = chat["transcript"]
    return json.loads(serialized)


def save_chat(username: str, session_id: str, transcript: list) -> bool:
    if not isinstance(transcript, list):
        raise TypeError("Chat transcript must be a list.")
    serialized = json.dumps(transcript, ensure_ascii=False, separators=(",", ":"))
    if len(serialized.encode("utf-8")) > MAX_CHAT_TRANSCRIPT_BYTES:
        # Keep the current in-session conversation usable; simply do not retain
        # an oversized snapshot in the bounded cross-rerun memory cache.
        return False
    now = _now()
    title = next(
        (item["query"][:48] for item in transcript if item.get("query")),
        "New chat",
    )
    with _lock:
        _purge_expired_chats_locked(now)
        chat = _chats.get(session_id)
        if chat is None or chat["username"] != username:
            return False
        chat.update(
            title=title,
            transcript=serialized,
            updated_at=now,
            expires_at=now + timedelta(hours=CHAT_TTL_HOURS),
        )
    return True


def delete_chat(username: str, session_id: str) -> None:
    with _lock:
        chat = _chats.get(session_id)
        if chat is not None and chat["username"] == username:
            del _chats[session_id]


def record_query(username: str, query_text: str) -> None:
    if not isinstance(username, str) or not username.strip():
        raise ValueError("A valid authenticated username is required.")
    if not isinstance(query_text, str):
        raise TypeError("Query text must be a string.")
    safe_query = mask_sensitive_identifiers(query_text).text
    with _lock:
        _audit.appendleft({
            "username": username,
            "query_text": safe_query,
            "submitted_at": _now().isoformat(),
        })


def recent_audit(limit: int = 500) -> list[dict]:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise TypeError("Audit limit must be an integer.")
    bounded_limit = min(max(limit, 1), MAX_AUDIT_RECORDS)
    with _lock:
        return [dict(item) for item in list(_audit)[:bounded_limit]]
