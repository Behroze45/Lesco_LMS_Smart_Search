import httpx
from rich.console import Console

from app.core.config import settings

OLLAMA_URL = settings.ollama_url
MODEL = settings.ollama_model

console = Console()


def ask_ollama(prompt: str, show_metrics: bool = True) -> str:
    payload = {
        "model": MODEL,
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
            f"[dim]Waiting for {MODEL}... "
            f"| Prompt characters: {len(prompt):,}[/dim]"
        )

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(OLLAMA_URL, json=payload)
    except httpx.ReadTimeout as error:
        raise ValueError(
            f"Local model '{MODEL}' did not finish within the 300-second "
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
            f"[dim]LLM completed in "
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
