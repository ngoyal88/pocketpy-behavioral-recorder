#!/usr/bin/env python3
"""Build the LLM prompt from events and call Groq."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

try:
    from groq import Groq
except ImportError:
    print("Error: the groq package is not installed. Run: pip install groq", file=sys.stderr)
    sys.exit(1)


GAME_SOURCE = '''
import recorder


class Player:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.hp = 100

    def update(self, delta):
        self.x += 2.0
        self.y += 0.5
        if self.x > 40 and self.x < 60 and self.hp > 0:
            self.hp = 0
        recorder.sample(self)
        if self.hp <= 0:
            self.x = 0.0
            self.y = 0.0
            self.hp = 100


player = Player(0, 0)


def game_loop(frames):
    for i in range(frames):
        player.update(0.016)
'''.strip()


def _load_env_file(base: Path) -> None:
    """Load base/.env into os.environ (KEY=VALUE). Does not override existing vars."""
    path = base / ".env"
    if not path.is_file():
        return
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "=" not in s:
            continue
        key, _, val = s.partition("=")
        key = key.strip()
        if not key:
            continue
        val = val.strip().strip('"').strip("'")
        if key not in os.environ:
            os.environ[key] = val


def _hotspot_summary(events: list) -> str:
    counts: dict[tuple[float, float], int] = {}
    for e in events:
        if not isinstance(e, dict) or e.get("type") != "DEATH":
            continue
        try:
            x = float(e["x"])
            y = float(e["y"])
        except (KeyError, TypeError, ValueError):
            continue
        key = (x, y)
        counts[key] = counts.get(key, 0) + 1

    if not counts:
        return "No death events were recorded in the telemetry."

    (x, y), n = max(counts.items(), key=lambda kv: kv[1])
    return (
        f"Players are dying repeatedly at position ({x}, {y}) — "
        f"{n} deaths recorded in this zone."
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass

    base = Path(__file__).resolve().parent
    _load_env_file(base)

    api_key = os.environ.get("groq_API_KEY") or os.environ.get("GROQ_API_KEY")
    if not api_key:
        print(
            "Error: groq_API_KEY (or GROQ_API_KEY) is not set in the environment or .env.",
            file=sys.stderr,
        )
        sys.exit(1)
    events_path = base / "events.json"
    try:
        with events_path.open(encoding="utf-8") as f:
            events = json.load(f)
    except FileNotFoundError:
        print(f"Error: {events_path} not found.", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as exc:
        print(f"Error: invalid JSON in events.json: {exc}", file=sys.stderr)
        sys.exit(1)

    if not isinstance(events, list):
        print("Error: events.json must contain a JSON array.", file=sys.stderr)
        sys.exit(1)

    hotspot = _hotspot_summary(events)

    system_text = (
        "You are an expert game designer who analyzes behavioral data to improve game feel."
    )
    user_request = (
        "the game feels unfair, can you identify why and suggest one specific fix."
    )

    full_prompt = (
        "=== SYSTEM ===\n"
        f"{system_text}\n\n"
        "=== BEHAVIORAL CONTEXT ===\n"
        f"{hotspot}\n\n"
        "=== GAME CODE ===\n"
        f"{GAME_SOURCE}\n\n"
        "=== USER REQUEST ===\n"
        f"{user_request}\n"
    )

    client = Groq(api_key=api_key)
    completion = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        max_tokens=300,
        messages=[{"role": "user", "content": full_prompt}],
    )

    text = completion.choices[0].message.content
    if text is None:
        print("", end="")
    else:
        print(text)


if __name__ == "__main__":
    main()
