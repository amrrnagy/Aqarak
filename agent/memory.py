"""Session memory interface with thread-safe in-memory and SQLite persistence."""

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Literal, Optional, Protocol
from uuid import uuid4

from pydantic import BaseModel, Field

from data.schemas import SavedSearch, UserPreferences

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SESSION_DB = ROOT / "data" / "processed" / "sessions.db"


class ConversationMessage(BaseModel):
    """A user, assistant, or tool-output entry retained in session memory."""

    role: Literal["user", "assistant", "tool"]
    content: str
    tool_name: str | None = None


class SessionState(BaseModel):
    """Snapshot of the state needed to plan a turn."""

    preferences: UserPreferences = Field(default_factory=UserPreferences)
    saved_searches: list[SavedSearch] = Field(default_factory=list)
    message_history: list[ConversationMessage] = Field(default_factory=list)


class MemoryStore(Protocol):
    """Storage contract that can be implemented by in-memory or remote stores."""

    def get_state(self, session_id: str) -> SessionState:
        """Return a detached snapshot of one session."""

    def update_preferences(
        self, session_id: str, preferences: UserPreferences
    ) -> None:
        """Replace a session's current preferences."""

    def save_search(
        self, session_id: str, filters: UserPreferences
    ) -> SavedSearch:
        """Persist a saved search in a session."""

    def get_searches(self, session_id: str) -> list[SavedSearch]:
        """Return saved searches for one session."""

    def add_message(
        self,
        session_id: str,
        role: Literal["user", "assistant", "tool"],
        content: str,
        tool_name: str | None = None,
    ) -> None:
        """Append a user or assistant message to the session history."""


class SessionMemory:
    """Thread-safe session memory backed by SQLite for saved searches."""

    def __init__(self, db_path: Optional[Path | str] = None) -> None:
        self._preferences: dict[str, UserPreferences] = {}
        self._searches: dict[str, list[SavedSearch]] = {}
        self._history: dict[str, list[ConversationMessage]] = {}
        self._lock = RLock()
        if db_path is not None:
            self._db_path: Optional[Path] = Path(db_path)
        elif DEFAULT_SESSION_DB.parent.is_dir():
            self._db_path = DEFAULT_SESSION_DB
        else:
            self._db_path = None
        if self._db_path is not None:
            self._init_db()

    def _init_db(self) -> None:
        assert self._db_path is not None
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS saved_searches (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    filters_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            rows = conn.execute(
                "SELECT id, session_id, filters_json, created_at FROM saved_searches ORDER BY created_at"
            ).fetchall()
        for search_id, session_id, filters_json, created_at in rows:
            try:
                saved = SavedSearch(
                    id=search_id,
                    session_id=session_id,
                    filters=UserPreferences.model_validate_json(filters_json),
                    created_at=datetime.fromisoformat(created_at),
                )
                self._searches.setdefault(session_id, []).append(saved)
            except Exception:  # noqa: BLE001
                logger.warning("Skipping corrupt saved search row %s", search_id)

    def get_state(self, session_id: str) -> SessionState:
        """Return preferences, searches, and history as detached model copies."""
        with self._lock:
            return SessionState(
                preferences=self._preferences.get(
                    session_id, UserPreferences()
                ).model_copy(deep=True),
                saved_searches=[
                    search.model_copy(deep=True)
                    for search in self._searches.get(session_id, [])
                ],
                message_history=[
                    message.model_copy(deep=True)
                    for message in self._history.get(session_id, [])
                ],
            )

    def update_preferences(
        self, session_id: str, preferences: UserPreferences
    ) -> None:
        """Replace preferences for a session."""
        if not session_id.strip():
            raise ValueError("session_id must not be empty")
        with self._lock:
            self._preferences[session_id] = preferences.model_copy(deep=True)
        logger.info("Updated session preferences", extra={"session_id": session_id})

    def save_search(
        self, session_id: str, filters: UserPreferences
    ) -> SavedSearch:
        """Store a copy of filters and persist to SQLite when available."""
        if not session_id.strip():
            raise ValueError("session_id must not be empty")
        saved = SavedSearch(
            id=str(uuid4()),
            session_id=session_id,
            filters=filters.model_copy(deep=True),
            created_at=datetime.now(timezone.utc),
        )
        with self._lock:
            self._searches.setdefault(session_id, []).append(saved)
            if self._db_path is not None:
                with sqlite3.connect(self._db_path) as conn:
                    conn.execute(
                        "INSERT INTO saved_searches (id, session_id, filters_json, created_at) VALUES (?, ?, ?, ?)",
                        (
                            saved.id,
                            saved.session_id,
                            json.dumps(saved.filters.model_dump(mode="json")),
                            saved.created_at.isoformat(),
                        ),
                    )
        logger.info(
            "Stored search in session memory",
            extra={"session_id": session_id, "search_id": saved.id},
        )
        return saved

    def get_searches(self, session_id: str) -> list[SavedSearch]:
        """Return saved searches for one session in insertion order."""
        with self._lock:
            return [
                search.model_copy(deep=True)
                for search in self._searches.get(session_id, [])
            ]

    def add_message(
        self,
        session_id: str,
        role: Literal["user", "assistant", "tool"],
        content: str,
        tool_name: str | None = None,
    ) -> None:
        """Append a message without logging its potentially sensitive content."""
        if not session_id.strip():
            raise ValueError("session_id must not be empty")
        with self._lock:
            self._history.setdefault(session_id, []).append(
                ConversationMessage(role=role, content=content, tool_name=tool_name)
            )
        logger.info(
            "Stored conversation message",
            extra={"session_id": session_id, "role": role, "tool_name": tool_name},
        )