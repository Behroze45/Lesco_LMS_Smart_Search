from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.llm.ollama_client import ask_groq


def test_groq_413_explains_input_token_budget_without_query_execution():
    response = MagicMock()
    response.is_error = True
    response.status_code = 413
    response.json.return_value = {
        "error": {
            "message": "Limit 7000 tokens per minute, requested 9711",
            "type": "tokens",
            "code": "request_too_large",
        }
    }
    response.headers = {}

    client = MagicMock()
    client.__enter__.return_value.post.return_value = response

    test_settings = SimpleNamespace(
        groq_api_key="test-key",
        groq_base_url="https://api.groq.com/openai/v1",
    )

    with (
        patch("app.llm.ollama_client.settings", test_settings),
        patch("app.llm.ollama_client.httpx.Client", return_value=client),
        pytest.raises(ValueError) as error,
    ):
        ask_groq("masked planner prompt", show_metrics=False)

    message = str(error.value)
    assert "input-size or input-tokens-per-minute limit (HTTP 413)" in message
    assert "Limit 7000 tokens per minute, requested 9711" in message
    assert "No database query was executed" in message
    assert "do not remove approved lms fields or relationships" in message.casefold()
    client.__enter__.return_value.post.assert_called_once()



def test_groq_413_hard_size_limit_does_not_recommend_waiting_for_rate_window():
    response = MagicMock()
    response.is_error = True
    response.status_code = 413
    response.json.return_value = {
        "error": {
            "message": "Maximum context length is 8192 tokens",
            "type": "invalid_request_error",
            "code": "context_length_exceeded",
        }
    }
    response.headers = {}

    client = MagicMock()
    client.__enter__.return_value.post.return_value = response
    test_settings = SimpleNamespace(
        groq_api_key="test-key",
        groq_base_url="https://api.groq.com/openai/v1",
    )

    with (
        patch("app.llm.ollama_client.settings", test_settings),
        patch("app.llm.ollama_client.httpx.Client", return_value=client),
        pytest.raises(ValueError) as error,
    ):
        ask_groq("masked planner prompt", show_metrics=False)

    message = str(error.value)
    assert "request-size limit was exceeded" in message
    assert "No database query was executed" in message
    assert "Wait for the provider's token window" not in message
    assert "without dropping approved LMS fields" in message
