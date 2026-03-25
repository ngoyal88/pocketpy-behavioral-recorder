"""
Cluster DEATH events into a 32x32 grid (200x200 world) and derive top hotspots.

Adapted from the standalone poc/summarizer.py for use as an importable module.
"""

from __future__ import annotations

from typing import Any

WORLD_WIDTH = 200
WORLD_HEIGHT = 200
GRID_COLS = 32
GRID_ROWS = 32


def cell_index(value: float, extent: int, cells: int) -> int:
    """Map a world coordinate into [0, cells - 1], matching the POC bucketing."""
    idx = int(value / extent * cells)
    if idx < 0:
        return 0
    if idx >= cells:
        return cells - 1
    return idx


def get_top_hotspots(events: list[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    """
    Count DEATH events per 32x32 cell and return up to ``limit`` hotspots.

    Each item has keys: rank, col, row, deaths.
    """
    cell_counts: dict[tuple[int, int], int] = {}
    for e in events:
        if not isinstance(e, dict) or e.get("type") != "DEATH":
            continue
        try:
            x = float(e["x"])
            y = float(e["y"])
        except (KeyError, TypeError, ValueError):
            continue
        col = cell_index(x, WORLD_WIDTH, GRID_COLS)
        row = cell_index(y, WORLD_HEIGHT, GRID_ROWS)
        key = (col, row)
        cell_counts[key] = cell_counts.get(key, 0) + 1

    ranked = sorted(
        cell_counts.items(),
        key=lambda item: (-item[1], item[0][0], item[0][1]),
    )
    out: list[dict[str, Any]] = []
    for i, ((col, row), n) in enumerate(ranked[:limit], start=1):
        out.append({"rank": i, "col": col, "row": row, "deaths": n})
    return out


def count_deaths(events: list[dict[str, Any]]) -> int:
    """Return how many events are DEATH type."""
    return sum(1 for e in events if isinstance(e, dict) and e.get("type") == "DEATH")


def format_behavioral_context(events: list[dict[str, Any]]) -> str:
    """
    Build the BEHAVIORAL CONTEXT section text using the top three hotspot lines.

    If there are no death events, returns a short placeholder sentence.
    """
    hotspots = get_top_hotspots(events, limit=3)
    if not hotspots:
        return "No death events were recorded in the telemetry."
    lines = [
        f"Hotspot {h['rank']}: cell(col={h['col']}, row={h['row']}) — {h['deaths']} deaths"
        for h in hotspots
    ]
    return "\n".join(lines)
