"""Explicitly opt-in local development authentication.

Production/Oracle deployments must integrate the original LMS identity provider.
This module deliberately refuses local demo credentials in those environments.
"""
import hashlib
import hmac
import os


def authenticate(username: str, password: str) -> dict | None:
    """Authenticate only an explicitly enabled non-Oracle development account."""
    if os.getenv("APP_ENV", "development").strip().lower() == "production":
        return None
    if os.getenv("DATABASE_TYPE", "oracle").strip().lower() == "oracle":
        return None
    if os.getenv("SMART_SEARCH_ENABLE_DEMO_AUTH", "").strip().lower() != "true":
        return None

    username = username.strip().lower()
    configured = {
        "admin": (os.getenv("SMART_SEARCH_ADMIN_PASSWORD", ""), "admin"),
        "employee": (os.getenv("SMART_SEARCH_EMPLOYEE_PASSWORD", ""), "employee"),
    }
    record = configured.get(username)
    if not record or not record[0]:
        hashlib.pbkdf2_hmac("sha256", password.encode(), b"lms-dev-only", 120_000)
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
