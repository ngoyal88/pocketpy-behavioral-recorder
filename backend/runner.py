"""
Execute the native pocketpy host binary and ingest events.json into SQLite.

The binary is expected to be built at ``poc/build/poc`` (or ``poc.exe`` on Windows).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from session import update_events, update_status

BACKEND_DIR: Path = Path(__file__).resolve().parent
PROJECT_ROOT: Path = BACKEND_DIR.parent

# Mirrors the embedded script in ``poc/main.c`` (default session telemetry profile).
DEFAULT_GAME_SCRIPT: str = """
import recorder

sim_frame = 0

class Player:
    def __init__(self):
        self.x = 0.0
        self.y = 0.0
        self.hp = 100
        self.zone = 0
        self.last_phase = -1

    def update(self, delta):
        global sim_frame
        f = sim_frame
        phase = min(2, f // 167)
        self.zone = phase
        if phase != self.last_phase:
            self.last_phase = phase
            if phase == 0:
                self.x = 0.0
                self.y = 0.0
            elif phase == 1:
                self.x = 72.0
                self.y = 38.0
            else:
                self.x = 125.0
                self.y = 95.0
            self.hp = 100
        if phase == 0:
            self.x += 2.0
            self.y += 0.5
            if self.hp > 0 and self.x > 38 and self.x < 48 and self.y > 8 and self.y < 14:
                self.hp = 0
                self.x = 42.0 + float(f % 5)
                self.y = 10.0 + float(f % 3)
        elif phase == 1:
            self.x += 2.0
            self.y += 1.62
            if self.hp > 0 and self.x > 124 and self.x < 136 and self.y > 80 and self.y < 90:
                self.hp = 0
                self.x = 130.0 + float(f % 5)
                self.y = 85.0 + float(f % 3)
        else:
            self.x += 1.8
            self.y += 2.2
            if self.hp > 0 and self.x > 166 and self.x < 175 and self.y > 146 and self.y < 155:
                self.hp = 0
                self.x = 170.0 + float(f % 5)
                self.y = 150.0 + float(f % 3)
        recorder.sample(self)
        if self.hp <= 0:
            self.hp = 100
            if phase == 0:
                self.x = 0.0
                self.y = 0.0
            elif phase == 1:
                self.x = 72.0
                self.y = 38.0
            else:
                self.x = 125.0
                self.y = 95.0

player = Player()

def game_loop(frames):
    global sim_frame
    for i in range(frames):
        sim_frame = i
        player.update(0.016)
""".strip()


def _poc_executable_path() -> Path:
    """
    Return the path to the compiled ``poc`` host.

    Tries ``<repo>/build/poc`` (typical when ``backend/`` sits next to the C sources)
    then ``<repo>/poc/build/poc`` (nested layout).
    """
    name = "poc.exe" if sys.platform == "win32" else "poc"
    candidates = [PROJECT_ROOT / "build" / name, PROJECT_ROOT / "poc" / "build" / name]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    tried = ", ".join(str(c) for c in candidates)
    raise FileNotFoundError(
        f"POC binary not found. Build the recorder host (CMake). Tried: {tried}"
    )


def run_poc_and_store_events(session_id: str) -> list[dict[str, object]]:
    """
    Copy the ``poc`` binary into a temporary directory, run it with a 30s timeout,
    read ``events.json`` from that directory, store it on the session, and return
    the parsed event list.

    On subprocess failure, timeout, or missing/invalid output, sets session status
    to ``failed`` and raises an exception for the API layer.
    """
    try:
        exe_src = _poc_executable_path()
    except FileNotFoundError:
        update_status(session_id, "failed")
        raise
    tmp = Path(tempfile.mkdtemp(prefix="poc-run-"))
    try:
        exe_dst = tmp / exe_src.name
        shutil.copy2(exe_src, exe_dst)
        if sys.platform != "win32":
            exe_dst.chmod(0o755)

        try:
            result = subprocess.run(
                [str(exe_dst)],
                cwd=str(tmp),
                timeout=30,
                capture_output=True,
                text=True,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            update_status(session_id, "failed")
            raise RuntimeError("poc subprocess timed out after 30 seconds") from exc

        if result.returncode != 0:
            err = result.stderr.strip() or result.stdout.strip() or "unknown error"
            update_status(session_id, "failed")
            raise RuntimeError(f"poc exited with code {result.returncode}: {err}")

        events_path = tmp / "events.json"
        if not events_path.is_file():
            update_status(session_id, "failed")
            raise FileNotFoundError(f"No events.json produced in {tmp}")

        raw = events_path.read_text(encoding="utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            update_status(session_id, "failed")
            raise ValueError(f"Invalid events.json: {exc}") from exc

        if not isinstance(data, list):
            update_status(session_id, "failed")
            raise ValueError("events.json must contain a JSON array")

        payload = json.dumps(data, ensure_ascii=False)
        update_events(session_id, payload)
        update_status(session_id, "completed")
        return data
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
