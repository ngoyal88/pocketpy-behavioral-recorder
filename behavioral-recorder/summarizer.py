#!/usr/bin/env python3
"""Summarize DEATH events from events.json (standard library only)."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def heatmap_char(n: int) -> str:
    if n == 0:
        return "."
    if n <= 3:
        return "+"
    return "#"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError, OSError):
            pass

    # One — read and parse events.json into a list of event dicts.
    path = Path(__file__).resolve().parent / "events.json"
    with path.open(encoding="utf-8") as f:
        events = json.load(f)

    # Two — filter only events where type is DEATH.
    deaths = [e for e in events if isinstance(e, dict) and e.get("type") == "DEATH"]

    # Three — world size and grid dimensions.
    world_width = 200
    world_height = 200
    grid_cols = 32
    grid_rows = 32

    # Four — bucket deaths into 32x32 cells; clamp col and row to [0, 31].
    cell_counts: dict[tuple[int, int], int] = {}
    for e in deaths:
        x = float(e["x"])
        y = float(e["y"])
        col = int(x / world_width * grid_cols)
        row = int(y / world_height * grid_rows)
        col = max(0, min(grid_cols - 1, col))
        row = max(0, min(grid_rows - 1, row))
        key = (col, row)
        cell_counts[key] = cell_counts.get(key, 0) + 1

    # Five — top 3 cells by death count.
    ranked = sorted(
        cell_counts.items(),
        key=lambda item: (-item[1], item[0][0], item[0][1]),
    )
    for i, ((col, row), n) in enumerate(ranked[:3], start=1):
        print(f"Hotspot {i}: cell(col={col}, row={row}) — {n} deaths")

    # Six — 16x16 heatmap: each display cell = sum of a 2x2 block in the 32x32 grid.
    heatmap_size = 16
    block_sums = [[0] * heatmap_size for _ in range(heatmap_size)]
    for br in range(heatmap_size):
        for bc in range(heatmap_size):
            total = 0
            for dy in range(2):
                for dx in range(2):
                    c = 2 * bc + dx
                    r = 2 * br + dy
                    total += cell_counts.get((c, r), 0)
            block_sums[br][bc] = total

    row_label_w = 3
    print(" " * row_label_w + "".join(str(c % 10) for c in range(heatmap_size)))
    for r in range(heatmap_size):
        prefix = f"{r:>{row_label_w - 1}} "
        print(prefix + "".join(heatmap_char(block_sums[r][c]) for c in range(heatmap_size)))

    # Seven — total death events processed.
    print(len(deaths))


if __name__ == "__main__":
    main()
