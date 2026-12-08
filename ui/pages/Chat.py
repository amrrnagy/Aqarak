import os
import uuid

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

import lib, logic
from lib import t

try:
    from dotenv import load_dotenv
    load_dotenv(logic.ROOT / ".env")
except ImportError:
    pass

lib.setup("Aqarak · Chat")
API = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
ENDPOINT = os.getenv("CHAT_ENDPOINT", "/v1/chat")  # change if your route differs
FIELD = os.getenv("CHAT_FIELD", "message")          # request body field for the question
hist = st.session_state.setdefault("chat", [])
sid = st.session_state.setdefault("sid", uuid.uuid4().hex)  # the API needs a session id to remember the chat


def show(m):
    with st.chat_message(m["role"]):
        st.markdown(m["text"])
        if m.get("secs"):
            st.caption(f"⏱ {m['secs']:.1f}s")
        for idx, spec in enumerate(m.get("charts") or []):
            if isinstance(spec, dict) and spec.get("data"):
                fig = go.Figure(data=spec["data"], layout=spec.get("layout", {}))
                st.plotly_chart(fig, width="stretch", key=f"chart_{id(m)}_{idx}")
        if m.get("cards") is not None and len(m["cards"]):
            lib.grid(m["cards"].head(4), f"ch{id(m)}", ncols=2)


for m in hist:
    show(m)

if q := st.chat_input(t("ask")):
    hist.append({"role": "user", "text": q})
    show(hist[-1])
    try:
        resp = requests.post(API + ENDPOINT, json={"session_id": sid, FIELD: q, "language": lib.lang()},
                             headers={"X-API-Key": os.getenv("API_KEY", "")}, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        text = next((data[k] for k in ("reply", "answer", "response", "message") if isinstance(data.get(k), str)), str(data))
        raw = next((data[k] for k in ("listings", "results", "cards") if isinstance(data.get(k), list)), [])
        cards = logic.normalize(pd.DataFrame(raw)) if raw and isinstance(raw[0], dict) else None
        charts = [c for c in (data.get("charts") or []) if isinstance(c, dict)]
        out = {
            "role": "assistant",
            "text": text,
            "cards": cards,
            "charts": charts,
            "secs": float(data.get("latency_ms") or 0) / 1000,
        }
    except requests.HTTPError as ex:  # the API answered with an error: show its own explanation
        detail = ex.response.text[:600] if ex.response is not None else str(ex)
        out = {"role": "assistant", "text": f"⚠ API error {ex.response.status_code} at {API}{ENDPOINT}\n\n```\n{detail}\n```"}
    except Exception as ex:  # noqa: BLE001  (API not running, wrong address, timeout…)
        out = {"role": "assistant", "text": f"⚠ {t('chat_err')} ({API}{ENDPOINT}): {ex}"}
    hist.append(out)
    show(out)