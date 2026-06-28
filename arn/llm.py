"""Optional OpenAI-compatible LLM client.

Summaries are generated with an LLM when an API key is configured via
environment variables; otherwise callers fall back to an offline extractive
summary. This keeps the pipeline fully runnable with zero secrets while still
producing high-quality output when a key is available.

Environment variables:
    OPENAI_API_KEY    - API key (required to enable the LLM path)
    OPENAI_BASE_URL   - API base, default https://api.openai.com/v1
    OPENAI_MODEL      - model name, default gpt-4o-mini
"""

from __future__ import annotations

import json
import os
import urllib.request


def is_enabled() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY"))


def complete(prompt: str, system: str | None = None, max_tokens: int = 900) -> str | None:
    """Call a chat-completions endpoint. Returns text, or None on failure."""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None

    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = json.dumps(
        {"model": model, "messages": messages, "temperature": 0.2, "max_tokens": max_tokens}
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
    except Exception as exc:  # noqa: BLE001
        print(f"  [llm] request failed, falling back to extractive: {exc}")
        return None
