from types import SimpleNamespace

from agent import context


def msg(role, text="x"):
    return SimpleNamespace(role=role, content=text, tool_name="search_listings" if role == "tool" else None)


def test_slim_cuts_long_strings_and_lists_but_keeps_short_values():
    big = {"id": "L1", "text": "a" * 1000, "items": list(range(50)), "price": 1500000}
    out = context.slim(big, max_chars=100, max_items=5)
    assert out["id"] == "L1" and out["price"] == 1500000
    assert len(out["text"]) <= 101 and out["text"].endswith("…")
    assert out["items"] == [0, 1, 2, 3, 4]


def test_trim_history_keeps_only_recent_messages_in_order():
    history = []
    for i in range(10):
        history += [msg("user", f"u{i}"), msg("tool", f"t{i}"), msg("assistant", f"a{i}")]
    kept = context.trim_history(history)
    chat = [m.content for m in kept if m.role != "tool"]
    tools = [m.content for m in kept if m.role == "tool"]
    assert len(chat) == context.MAX_CHAT_MESSAGES and chat[-1] == "a9"
    assert tools == [f"t{i}" for i in range(10 - context.MAX_TOOL_MESSAGES, 10)]
    assert kept == [m for m in history if m in kept]          # original order preserved


def test_slim_json_text_handles_json_and_plain_text():
    text = context.slim_json_text('{"a": "' + "z" * 500 + '"}', max_chars=50)
    assert len(text) < 100
    assert context.slim_json_text("not json " * 100, max_chars=20).endswith("…")