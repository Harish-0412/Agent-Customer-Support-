from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class InboundType(StrEnum):
    SESSION_START = "session.start"
    AUDIO_CHUNK = "audio.chunk"
    AUDIO_COMMIT = "audio.commit"
    INTERRUPT = "interrupt"
    SESSION_END = "session.end"


class OutboundType(StrEnum):
    SESSION_READY = "session.ready"
    SESSION_STARTED = "session.started"
    SESSION_ENDED = "session.ended"
    AUDIO_ACCEPTED = "audio.accepted"
    TRANSCRIPT_PARTIAL = "transcript.partial"
    TRANSCRIPT_FINAL = "transcript.final"
    AGENT_RESPONSE = "agent.response"
    ERROR = "error"


class ClientMessage(BaseModel):
    type: InboundType
    audio: str | None = None
    sequence: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ServerMessage(BaseModel):
    type: OutboundType
    session_id: str
    status: str = "ok"
    turn: int | None = None
    text: str | None = None
    sequence: int | None = None
    bytes_received: int | None = None
    reason: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    environment: str
