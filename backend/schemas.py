"""Pydantic v2 request and response models for the vibe-coding agent API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    """JSON body for POST /sessions/{id}/analyze."""

    message: str = Field(..., min_length=1, description="User message for the agent.")


class SessionCreateResponse(BaseModel):
    """Response after creating a session and running the pocketpy simulation."""

    session_id: str
    event_count: int
    status: str


class AnalyzeResponse(BaseModel):
    """Response from the Groq-backed analyze endpoint."""

    session_id: str
    message: str
    suggestion: str


class HotspotItem(BaseModel):
    """One grid cell in the 32x32 death heatmap."""

    rank: int
    col: int
    row: int
    deaths: int


class SessionDetailResponse(BaseModel):
    """Full session record including parsed telemetry and hotspot summary."""

    session_id: str
    created_at: str
    game_script: str
    status: str
    events: list[dict[str, Any]]
    hotspots: list[HotspotItem]
    death_total: int
