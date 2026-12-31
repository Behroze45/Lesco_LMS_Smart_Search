"""Safe user-facing errors for the LMS search UI."""

import httpx
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError


def safe_user_error_message(error: Exception) -> str:
    """Avoid exposing SQL, bind values, provider payloads, or validation inputs."""
    if isinstance(error, SQLAlchemyError):
        return (
            "The LMS database could not complete this request. "
            "Please retry or contact the system administrator."
        )
    if isinstance(error, httpx.HTTPError):
        return (
            "The language service is temporarily unavailable. "
            "Please retry shortly."
        )
    if isinstance(error, ValidationError):
        return (
            "The search request could not be validated. "
            "Please revise the query and try again."
        )
    if isinstance(error, ValueError):
        # Application-generated ValueErrors contain actionable, validated
        # request guidance. Unexpected exception types remain deliberately opaque.
        message = str(error).strip()
        return message or "The search could not be completed. Please try again."
    return "The search could not be completed. Please try again."
