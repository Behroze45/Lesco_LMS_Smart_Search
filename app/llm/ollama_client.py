"""LLM provider clients. Search planning stays separate from database access."""

import httpx
from rich.console import Console

from app.core.config import settings

OLLAMA_URL = settings.ollama_url
OLLAMA_MODEL = settings.ollama_model
GROQ_MODEL = settings.groq_model

console = Console()


def ask_ollama(prompt: str, show_metrics: bool = True) -> str:
    """Compatibility entry point used by the search service and its tests.

    The selected provider is explicit in LLM_PROVIDER. There is deliberately
    no silent provider fallback: a failed cloud request must not unexpectedly
    send a query to a different service.
    """
    if settings.llm_provider == "groq":
        return ask_groq(prompt, show_metrics=show_metrics)
    return _ask_local_ollama(prompt, show_metrics=show_metrics)


def _ask_local_ollama(prompt: str, show_metrics: bool = True) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "think": False,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0, "num_ctx": 6144, "num_predict": 700},
        "keep_alive": "10m",
    }
    timeout = httpx.Timeout(connect=10.0, read=300.0, write=30.0, pool=10.0)

    if show_metrics:
        console.print(
            f"[dim]Waiting for local {OLLAMA_MODEL}... "
            f"| Prompt characters: {len(prompt):,}[/dim]"
        )

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(OLLAMA_URL, json=payload)
    except httpx.ReadTimeout as error:
        raise ValueError(
            f"Local model '{OLLAMA_MODEL}' did not finish within the 300-second "
            "response timeout. No database query was executed. Check the "
            "Ollama server output and local model performance."
        ) from error
    except httpx.ConnectError as error:
        raise ValueError(
            f"Cannot connect to local Ollama at {OLLAMA_URL}. "
            "Confirm that Ollama is running and the model is available."
        ) from error

    response.raise_for_status()
    result = response.json()
    message = result.get("message", {})
    content = message.get("content", "").strip()

    if show_metrics:
        console.print(
            f"[dim]Local LLM completed in "
            f"{result.get('total_duration', 0) / 1_000_000_000:.2f}s"
            f" | Prompt tokens: {result.get('prompt_eval_count', 0)}"
            f" | Generated tokens: {result.get('eval_count', 0)}"
            f" | Finish reason: {result.get('done_reason', 'unknown')}[/dim]"
        )

    if result.get("done_reason") == "length":
        raise ValueError(
            "The local model response was truncated at the context/output limit. "
            "No search was executed; please retry after reducing prompt size "
            "or adjusting the local model context."
        )
    if not content:
        raise ValueError(
            "The local model returned an empty response. "
            f"Finish reason: {result.get('done_reason', 'unknown')}"
        )
    return content


def ask_groq(prompt: str, show_metrics: bool = True) -> str:
    """Send only the already-masked planning prompt to Groq's API."""
    if not settings.groq_api_key:
        raise ValueError(
            "LLM_PROVIDER is set to 'groq' but GROQ_API_KEY is empty. "
            "Add the key to your local .env file; do not paste it into chat."
        )

    payload = {
        "model": GROQ_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_completion_tokens": 300,
        "reasoning_effort": "none",
        "reasoning_format": "hidden",
        "response_format": {"type": "json_object"},
        "stream": False,
    }
    timeout = httpx.Timeout(connect=10.0, read=90.0, write=30.0, pool=10.0)
    endpoint = f"{settings.groq_base_url}/chat/completions"

    if show_metrics:
        console.print(
            f"[dim]Waiting for Groq {GROQ_MODEL}... "
            f"| Prompt characters: {len(prompt):,}[/dim]"
        )

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                endpoint,
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                json=payload,
            )
    except httpx.TimeoutException as error:
        raise ValueError(
            "Groq did not respond within 90 seconds. No database query was "
            "executed. Check connectivity or retry later."
        ) from error
    except httpx.ConnectError as error:
        raise ValueError(
            "Cannot connect to the Groq API. Check internet connectivity "
            "and the configured Groq endpoint."
        ) from error

    if response.is_error:
        status = response.status_code
        try:
            error_payload = response.json().get("error", {})
            api_message = error_payload.get("message")
            api_type = error_payload.get("type")
            api_code = error_payload.get("code")
        except (ValueError, AttributeError):
            api_message = response.text[:1000]
            api_type = None
            api_code = None

        diagnostic = api_message or "No additional error detail was supplied."
        if api_type:
            diagnostic = f"{api_type}: {diagnostic}"
        if api_code:
            diagnostic = f"{diagnostic} (code: {api_code})"

        if status == 401:
            detail = "Groq rejected the API key (HTTP 401). Check GROQ_API_KEY."
        elif status == 403:
            detail = (
                "Groq denied access to this model or account (HTTP 403). "
                "Check model availability and your account's plan limits."
            )
        elif status == 404:
            detail = (
                f"Groq model or endpoint was not found (HTTP 404): {GROQ_MODEL}. "
                "Verify the model ID in the Groq console."
            )
        elif status == 413:
            token_window_limited = any(
                marker in diagnostic.casefold()
                for marker in ("tokens per minute", "token per minute", "itpm")
            )
            if token_window_limited:
                guidance = (
                    "Wait for the provider's token window to reset before "
                    "retrying. Do not remove approved LMS fields or "
                    "relationships to work around a temporary rate limit."
                )
            else:
                guidance = (
                    "The configured model's request-size limit was exceeded. "
                    "Review prompt-size/model limits without dropping approved "
                    "LMS fields, relationships, or security constraints."
                )
            detail = (
                "Groq rejected the prompt because it exceeded an input-size "
                "or input-tokens-per-minute limit (HTTP 413). "
                f"API detail: {diagnostic} No database query was executed. "
                f"{guidance}"
            )
        elif status == 429:
            rate_headers = {
                key: response.headers.get(key)
                for key in (
                    "retry-after",
                    "x-ratelimit-limit-requests",
                    "x-ratelimit-remaining-requests",
                    "x-ratelimit-reset-requests",
                    "x-ratelimit-limit-tokens",
                    "x-ratelimit-remaining-tokens",
                    "x-ratelimit-reset-tokens",
                )
                if response.headers.get(key)
            }
            rate_details = ", ".join(
                f"{key}={value}" for key, value in rate_headers.items()
            )
            detail = (
                "Groq free-tier rate or token limit was reached (HTTP 429). "
                f"API detail: {diagnostic} "
                f"Rate-limit headers: {rate_details or 'not supplied'}. "
                "Wait for the limit window to reset; this application will "
                "not upgrade or enable billing automatically."
            )
        else:
            detail = f"Groq API returned HTTP {status}: {diagnostic}"
        raise ValueError(f"{detail} No database query was executed.")

    result = response.json()
    choices = result.get("choices") or []
    if not choices:
        raise ValueError("Groq returned no completion choices. No database query was executed.")

    choice = choices[0]
    message = choice.get("message") or {}
    content = (message.get("content") or "").strip()
    finish_reason = choice.get("finish_reason", "unknown")
    usage = result.get("usage") or {}

    if show_metrics:
        console.print(
            f"[dim]Groq completed"
            f" | Model: {result.get('model', GROQ_MODEL)}"
            f" | Prompt tokens: {usage.get('prompt_tokens', 'n/a')}"
            f" | Generated tokens: {usage.get('completion_tokens', 'n/a')}"
            f" | Finish reason: {finish_reason}[/dim]"
        )

    if finish_reason == "length":
        raise ValueError(
            "Groq truncated the response at the output-token limit. "
            "No database query was executed."
        )
    if not content:
        raise ValueError(
            f"Groq returned an empty response (finish reason: {finish_reason}). "
            "No database query was executed."
        )
    return content
