"""FastAPI entry point for the vibe-coding agent backend (GSoC / pocketpy POC)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, status

from agent import analyze
from docker_runner import DEFAULT_GAME_SCRIPT, ensure_image, run_poc_and_store_events
from schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    HotspotItem,
    SessionCreateResponse,
    SessionDetailResponse,
)
from session import create_session, get_session, init_db
from summarizer import count_deaths, get_top_hotspots

BACKEND_DIR: Path = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app: FastAPI) -> Any:
    """Load environment variables, create SQLite schema, then serve requests."""
    load_dotenv(BACKEND_DIR / ".env")
    init_db()
    try:
        ensure_image()
    except Exception:
        # Keep API process alive; runner will return [] and mark failed sessions on errors.
        pass
    yield


app = FastAPI(
    title="Vibe coding agent",
    description="Behavioral recorder telemetry + Groq suggestions for pocketpy games.",
    lifespan=lifespan,
)


@app.post(
    "/sessions",
    response_model=SessionCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_session_endpoint() -> SessionCreateResponse:
    """
    Create a session with the default embedded game script, run the native ``poc``
    host, and persist ``events.json`` into SQLite.
    """
    session_id: str = create_session(DEFAULT_GAME_SCRIPT)
    try:
        events = run_poc_and_store_events(session_id)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    if len(events) == 0:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Runner did not produce any events. Container execution likely failed.",
        )
    return SessionCreateResponse(
        session_id=session_id,
        event_count=len(events),
        status="completed",
    )


@app.post("/sessions/{session_id}/analyze", response_model=AnalyzeResponse)
def analyze_session(session_id: str, body: AnalyzeRequest) -> AnalyzeResponse:
    """
    Run the Groq agent on the stored session telemetry with the user's message.
    """
    try:
        suggestion = analyze(session_id, body.message)
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found.",
        ) from exc
    except RuntimeError as exc:
        msg = str(exc)
        if "GROQ_API_KEY" in msg:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=msg,
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=msg,
        ) from exc
    return AnalyzeResponse(
        session_id=session_id,
        message=body.message,
        suggestion=suggestion,
    )


@app.get("/sessions/{session_id}", response_model=SessionDetailResponse)
def read_session(session_id: str) -> SessionDetailResponse:
    """Return the full session row, parsed events, and top hotspot summary."""
    try:
        row = get_session(session_id)
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found.",
        ) from exc
    events: list[dict[str, Any]] = row.get("events") or []
    if not isinstance(events, list):
        events = []
    raw_hotspots = get_top_hotspots(events, limit=3)
    hotspots = [HotspotItem.model_validate(h) for h in raw_hotspots]
    return SessionDetailResponse(
        session_id=str(row["id"]),
        created_at=str(row["created_at"]),
        game_script=str(row["game_script"]),
        status=str(row["status"]),
        events=events,
        hotspots=hotspots,
        death_total=count_deaths(events),
    )
