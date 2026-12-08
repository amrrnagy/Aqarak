"""Test each configured language model on its own and print the exact error.

Run from the project root:   python scripts/check_llm.py
Reads the same .env as the API (LLM_*, LLM_BACKUP_*, LLM_BACKUP2_*). Does not need the API to be running.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import llm  # noqa: E402
from agent.planner import TOOL_DEFINITIONS  # noqa: E402

HINTS = {
    401: "The API key is wrong or missing. Check the key in .env.",
    403: "The key is not allowed to use this model or region. Check the key and the provider's console.",
    404: "The model name is wrong or not available to this key. Check the model name in .env.",
    400: "The provider rejected the request (often the tool/schema format or a wrong model name).",
    413: "The request is too large for this model's limit.",
    429: "Rate limit or quota reached (requests or tokens per minute/day). Wait, or use another model.",
}


def explain(exc: Exception) -> str:
    status = getattr(exc, "status_code", None)
    cause = exc.__cause__ or exc
    text = f"{type(exc).__name__} status={status}: {exc}"
    if cause is not exc:
        text += f"\n      cause: {type(cause).__name__}: {str(cause)[:500]}"
    hint = HINTS.get(status or getattr(cause, "status_code", None) or 0)
    return text + (f"\n      hint: {hint}" if hint else "")


def attempt(name: str, client: llm.LLMClient, messages, tools=()) -> None:
    start = time.perf_counter()
    try:
        reply = client.chat(messages, tools)
    except Exception as exc:  # noqa: BLE001
        print(f"   FAIL  {name} ({time.perf_counter() - start:.1f}s)\n      {explain(exc)}")
        return
    shown = ", ".join(c.name for c in reply.tool_calls) if reply.tool_calls else reply.content[:60]
    print(f"   ok    {name} ({time.perf_counter() - start:.1f}s) -> {shown}")


def main() -> None:
    llm._load_env()
    for prefix in ("LLM", "LLM_BACKUP", "LLM_BACKUP2"):
        if prefix != "LLM" and not os.getenv(f"{prefix}_API_KEY", "").strip():
            continue
        provider, model = os.getenv(f"{prefix}_PROVIDER", ""), os.getenv(f"{prefix}_MODEL", "")
        print(f"\n{prefix}: provider={provider or '(default)'} model={model or '(default)'}")
        try:
            client = llm._client_from_env(prefix, default_provider="openai" if prefix == "LLM" else "groq")
        except Exception as exc:  # noqa: BLE001
            print(f"   FAIL  setup: {explain(exc)}")
            continue
        attempt("plain answer", client, [{"role": "user", "content": "Reply with the single word OK."}])
        attempt("tool call (what the planner does)", client, [
            {"role": "system", "content": "Choose tools only when needed."},
            {"role": "user", "content": '{"current_request": "villa in New Cairo under 20 million", "language": "en"}'},
        ], TOOL_DEFINITIONS)


if __name__ == "__main__":
    main()