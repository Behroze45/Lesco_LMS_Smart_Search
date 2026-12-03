import httpx
from rich.console import Console

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen3.5:4b"

console = Console()


def ask_ollama(prompt: str, show_metrics: bool = True) -> str:
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "user",
                "content": prompt,
            }
        ],
        "think": False,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0,
            "num_ctx": 6144,
            "num_predict": 700,
        },
        "keep_alive": "10m",
    }

    timeout = httpx.Timeout(
        connect=10.0,
        read=300.0,
        write=30.0,
        pool=10.0,
    )

    if show_metrics:
        console.print("[dim]Waiting for Qwen 3.5 4B...[/dim]")

    with httpx.Client(timeout=timeout) as client:
        response = client.post(
            OLLAMA_URL,
            json=payload,
        )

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
            "Qwen response was truncated at the context/output limit. "
            "No search was executed; please retry after reducing prompt size "
            "or adjusting the local model context."
        )

    if not content:
        raise ValueError(
            "Qwen returned an empty response. "
            f"Finish reason: {result.get('done_reason', 'unknown')}"
        )

    return content
