from datetime import UTC, datetime, timedelta

import pytest

from app.ui import persistence


def setup_function():
    with persistence._lock:
        persistence._chats.clear()
        persistence._audit.clear()


def test_chat_history_is_available_to_owner_and_expires_after_two_hours(monkeypatch):
    now = datetime(2026, 12, 31, 6, 0, tzinfo=UTC)
    monkeypatch.setattr(persistence, "_now", lambda: now)

    session_id = persistence.create_chat("employee-1")
    transcript = [{"query": "show my cases", "response": {"action": "search"}}]
    assert persistence.save_chat("employee-1", session_id, transcript) is True
    assert persistence.load_chat("employee-1", session_id) == transcript
    assert persistence.list_chats("employee-1")[0]["session_id"] == session_id
    assert persistence.load_chat("employee-2", session_id) is None

    monkeypatch.setattr(persistence, "_now", lambda: now + timedelta(hours=2, seconds=1))
    assert persistence.load_chat("employee-1", session_id) is None
    assert persistence.list_chats("employee-1") == []


def test_chat_activity_refreshes_two_hour_expiry(monkeypatch):
    now = datetime(2026, 12, 31, 6, 0, tzinfo=UTC)
    current = {"value": now}
    monkeypatch.setattr(persistence, "_now", lambda: current["value"])

    session_id = persistence.create_chat("employee-1")
    persistence.save_chat(
        "employee-1",
        session_id,
        [{"query": "first", "response": {"action": "reject"}}],
    )
    current["value"] = now + timedelta(hours=1, minutes=30)
    assert persistence.load_chat("employee-1", session_id) is not None

    current["value"] = now + timedelta(hours=3)
    assert persistence.load_chat("employee-1", session_id) is not None

    current["value"] = now + timedelta(hours=5, minutes=1)
    assert persistence.load_chat("employee-1", session_id) is None


def test_chat_delete_and_update_are_scoped_to_owner():
    session_id = persistence.create_chat("employee-1")
    assert persistence.save_chat(
        "employee-1",
        session_id,
        [{"query": "case details", "response": {"action": "search"}}],
    )
    assert not persistence.save_chat(
        "employee-2",
        session_id,
        [{"query": "unauthorized", "response": {"action": "search"}}],
    )
    persistence.delete_chat("employee-2", session_id)
    assert persistence.load_chat("employee-1", session_id) is not None
    persistence.delete_chat("employee-1", session_id)
    assert persistence.load_chat("employee-1", session_id) is None


def test_query_audit_masks_sensitive_identifiers_and_is_bounded():
    persistence.record_query("employee-1", "Find advocate with number 03245886954")
    rows = persistence.recent_audit()
    assert len(rows) == 1
    assert "03245886954" not in rows[0]["query_text"]
    assert "__PHONE_1__" in rows[0]["query_text"]

    for index in range(persistence.MAX_AUDIT_RECORDS + 2):
        persistence.record_query("employee-1", f"query {index}")
    rows = persistence.recent_audit(persistence.MAX_AUDIT_RECORDS + 50)
    assert len(rows) == persistence.MAX_AUDIT_RECORDS
    assert rows[0]["query_text"] == f"query {persistence.MAX_AUDIT_RECORDS + 1}"


def test_query_audit_rejects_oversized_input_before_retaining_it():
    with pytest.raises(ValueError, match="too long"):
        persistence.record_query("employee-1", "x" * 2_001)
    assert persistence.recent_audit() == []


def test_initialize_stores_does_not_create_local_sqlite_database():
    persistence.initialize_stores()
    assert not hasattr(persistence, "sqlite3")
