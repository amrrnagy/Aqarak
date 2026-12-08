"""Keep the text sent to the language model small.

Free-tier models have tight tokens-per-minute limits. Without a cap, every turn re-sent every earlier
search result, so the prompt grew with each question (slower answers, then rate-limit errors).
Only the last few messages and the last few tool outputs are kept, and long strings and lists are cut.
"""

from __future__ import annotations

import json
import os
from typing import Any, Sequence

MAX_CHAT_MESSAGES = int(os.getenv("AGENT_HISTORY_MESSAGES", "6"))  # user + assistant messages kept
MAX_TOOL_MESSAGES = int(os.getenv("AGENT_TOOL_MESSAGES", "2"))     # earlier tool outputs kept
PRIOR_MAX_CHARS = 200      # per string, for earlier turns
CURRENT_MAX_CHARS = 700    # per string, for this turn's results
MAX_ITEMS = 8              # per list


def slim(value: Any, max_chars: int = PRIOR_MAX_CHARS, max_items: int = MAX_ITEMS) -> Any:
    """Return a copy of JSON-like ``value`` with long strings and long lists cut."""
    if isinstance(value, str):
        return value if len(value) <= max_chars else value[:max_chars].rstrip() + "…"
    if isinstance(value, dict):
        return {k: slim(v, max_chars, max_items) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [slim(v, max_chars, max_items) for v in value[:max_items]]
    return value


def slim_json_text(content: str, max_chars: int = PRIOR_MAX_CHARS) -> str:
    """``slim`` for a JSON string (a stored tool output); non-JSON text is only shortened."""
    try:
        return json.dumps(slim(json.loads(content), max_chars), ensure_ascii=False, sort_keys=True)
    except ValueError:
        return slim(content, max_chars)


def trim_history(history: Sequence[Any]) -> list[Any]:
    """Last ``MAX_CHAT_MESSAGES`` user/assistant messages plus last ``MAX_TOOL_MESSAGES`` tool messages."""
    chat = [m for m in history if m.role != "tool"]
    tools = [m for m in history if m.role == "tool"]
    keep = {id(m) for m in (chat[-MAX_CHAT_MESSAGES:] if MAX_CHAT_MESSAGES > 0 else [])}
    keep |= {id(m) for m in (tools[-MAX_TOOL_MESSAGES:] if MAX_TOOL_MESSAGES > 0 else [])}
    return [m for m in history if id(m) in keep]
    