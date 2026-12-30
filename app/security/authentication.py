"""Fail-closed authentication boundary pending BSS Sanctum integration."""


def authenticate(username: str, password: str) -> dict | None:
    """Reject standalone credentials; authenticate through original BSS/LMS only.

    The Smart Search repository does not contain the BSS auth:sanctum middleware
    or session-validation contract. Accepting local credentials or trusting client
    supplied identity would bypass LMS roles and permissions, so this boundary
    intentionally rejects every standalone login until the integration is wired.
    """
    del username, password
    return None
