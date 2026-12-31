import httpx
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.ui.errors import safe_user_error_message


def test_database_error_does_not_expose_sql_or_bound_values():
    error = OperationalError(
        "SELECT * FROM LMS.CASES WHERE CNIC = :value",
        {"value": "3520212345671"},
        Exception("ORA-00942: table or view does not exist"),
    )
    message = safe_user_error_message(error)
    assert "3520212345671" not in message
    assert "SELECT" not in message
    assert "ORA-00942" not in message


def test_http_error_does_not_expose_provider_details():
    error = httpx.ConnectError("https://provider.invalid/api?token=secret")
    message = safe_user_error_message(error)
    assert "secret" not in message
    assert "provider.invalid" not in message


def test_validation_error_does_not_expose_rejected_input():
    try:
        from pydantic import BaseModel

        class Request(BaseModel):
            customer_id: int

        Request(customer_id="3520212345671-sensitive")
    except ValidationError as error:
        message = safe_user_error_message(error)
    assert "3520212345671-sensitive" not in message


def test_safe_application_errors_keep_actionable_message():
    assert safe_user_error_message(ValueError("Use YYYY-MM-DD.")) == "Use YYYY-MM-DD."



def test_unexpected_exception_does_not_expose_internal_details():
    error = RuntimeError("connection string contains password=super-secret")
    message = safe_user_error_message(error)
    assert message == "The search could not be completed. Please try again."
    assert "super-secret" not in message


def test_type_error_does_not_expose_internal_details():
    error = TypeError("unexpected value 3520212345671")
    message = safe_user_error_message(error)
    assert message == "The search could not be completed. Please try again."
    assert "3520212345671" not in message
