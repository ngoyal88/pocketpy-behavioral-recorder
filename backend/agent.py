"""Agentic core: assemble prompts from session telemetry and call Groq."""

from __future__ import annotations

import os
from typing import Any

from groq import Groq

from session import get_session
from summarizer import format_behavioral_context

GROQ_MODEL: str = "llama-3.3-70b-versatile"
MAX_TOKENS: int = 400

SYSTEM_TEXT: str = (
    "You are an expert game designer who analyzes behavioral data to improve game feel."
)


def assemble_full_prompt(game_script: str, events: list[dict[str, Any]], user_message: str) -> str:
    """
    Build the four-section prompt string (SYSTEM, BEHAVIORAL CONTEXT, GAME CODE,
    USER REQUEST) using the same structure as ``poc/prompt_builder.py``.
    """
    behavioral = format_behavioral_context(events)
    return (
        "=== SYSTEM ===\n"
        f"{SYSTEM_TEXT}\n\n"
        "=== BEHAVIORAL CONTEXT ===\n"
        f"{behavioral}\n\n"
        "=== GAME CODE ===\n"
        f"{game_script.strip()}\n\n"
        "=== USER REQUEST ===\n"
        f"{user_message.strip()}\n"
    )


def analyze(session_id: str, user_message: str) -> str:
    """
    Load the session from SQLite, derive behavioral context from stored events,
    assemble the full prompt, call Groq (Llama 3.3 70B), and return the model's
    text reply.

    Raises ``KeyError`` if the session id does not exist.
    Raises ``RuntimeError`` if ``GROQ_API_KEY`` is missing from the environment.
    """
    row = get_session(session_id)
    events = row.get("events") or []
    if not isinstance(events, list):
        events = []
    game_script = str(row.get("game_script") or "")
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not set in the environment.")
    full_prompt = assemble_full_prompt(game_script, events, user_message)
    client = Groq(api_key=api_key)
    completion = client.chat.completions.create(
        model=GROQ_MODEL,
        max_tokens=MAX_TOKENS,
        messages=[{"role": "user", "content": full_prompt}],
    )
    text = completion.choices[0].message.content
    if text is None:
        return ""
    return text
