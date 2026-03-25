"""SQLite session storage for the behavioral recorder backend (stdlib sqlite3 only)."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH: Path = Path(__file__).resolve().parent / "sessions.db"


def _connect() -> sqlite3.Connection:
    """Open a SQLite connection to the sessions database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create the sessions table if it does not exist."""
    conn = _connect()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                game_script TEXT NOT NULL,
                events TEXT,
                status TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def create_session(game_script: str) -> str:
    """
    Insert a new session row and return its UUID.

    The game_script column stores the embedded script associated with this session
    (for prompts and auditing); the native host binary may still use its own
    baked-in script unless a custom runner is added later.
    """
    session_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO sessions (id, created_at, game_script, events, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, created_at, game_script, None, "pending"),
        )
        conn.commit()
    finally:
        conn.close()
    return session_id


def get_session(session_id: str) -> dict[str, Any]:
    """
    Fetch one session by id and return a plain dict.

    The events column is returned as a parsed Python list when JSON is valid;
    otherwise events is an empty list.
    """
    conn = _connect()
    try:
        cur = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
        row = cur.fetchone()
    finally:
        conn.close()
    if row is None:
        raise KeyError(session_id)
    d = dict(row)
    raw = d.get("events")
    if raw is None or raw == "":
        d["events"] = []
    else:
        try:
            parsed = json.loads(raw)
            d["events"] = parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            d["events"] = []
    return d


def update_events(session_id: str, events_json: str) -> None:
    """Persist the JSON array of events for a session."""
    conn = _connect()
    try:
        conn.execute(
            "UPDATE sessions SET events = ? WHERE id = ?",
            (events_json, session_id),
        )
        conn.commit()
    finally:
        conn.close()


def update_status(session_id: str, status: str) -> None:
    """Update the status string (e.g. pending, completed, failed)."""
    conn = _connect()
    try:
        conn.execute(
            "UPDATE sessions SET status = ? WHERE id = ?",
            (status, session_id),
        )
        conn.commit()
    finally:
        conn.close()
