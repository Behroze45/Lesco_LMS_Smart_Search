"""Temporary development authentication for the Smart Search UI.

Replace these demo credentials with an approved identity provider before production.
"""
import hashlib
import hmac
import os

DEMO_USERS = {
    "admin": ("admin123", "admin"),
    "employee": ("employee123", "employee"),
}


def authenticate(username: str, password: str) -> dict | None:
    username = username.strip().lower()
    configured = {
        "admin": (
            os.getenv("SMART_SEARCH_ADMIN_PASSWORD", DEMO_USERS["admin"][0]),
            "admin",
        ),
        "employee": (
            os.getenv("SMART_SEARCH_EMPLOYEE_PASSWORD", DEMO_USERS["employee"][0]),
            "employee",
        ),
    }
    record = configured.get(username)
    if not record:
        # Perform a dummy hash to reduce username timing differences.
        hashlib.pbkdf2_hmac("sha256", password.encode(), b"lms-demo", 120_000)
        return None
    expected, role = record
    candidate = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), username.encode(), 120_000
    )
    reference = hashlib.pbkdf2_hmac(
        "sha256", expected.encode(), username.encode(), 120_000
    )
    if hmac.compare_digest(candidate, reference):
        return {"username": username, "role": role}
    return None
