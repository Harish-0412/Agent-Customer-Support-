from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class SessionEvent:
    type: str
    at: datetime
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class VoiceSession:
    session_id: str
    max_event_history: int
    modality: str = "voice"
    connected: bool = False
    started_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
    turn_count: int = 0
    interrupted: bool = False
    audio_buffer: bytearray = field(default_factory=bytearray)
    event_history: list[SessionEvent] = field(default_factory=list)
    active_response_task: asyncio.Task[None] | None = None

    @property
    def buffered_bytes(self) -> int:
        return len(self.audio_buffer)

    def mark_connected(self) -> None:
        self.connected = True
        self.updated_at = utc_now()
        self.record("session.connected")

    def mark_disconnected(self) -> None:
        self.connected = False
        self.updated_at = utc_now()
        self.record("session.disconnected")

    def record(self, event_type: str, **metadata: Any) -> None:
        self.event_history.append(SessionEvent(type=event_type, at=utc_now(), metadata=metadata))
        if len(self.event_history) > self.max_event_history:
            self.event_history = self.event_history[-self.max_event_history :]
        self.updated_at = utc_now()

    def append_audio(self, chunk: bytes, sequence: int | None = None) -> int:
        self.audio_buffer.extend(chunk)
        self.record("audio.chunk", sequence=sequence, bytes=len(chunk))
        return len(self.audio_buffer)

    def commit_audio(self) -> bytes:
        audio = bytes(self.audio_buffer)
        self.audio_buffer.clear()
        self.turn_count += 1
        self.interrupted = False
        self.record("audio.commit", turn=self.turn_count, bytes=len(audio))
        return audio

    def clear_audio(self) -> None:
        bytes_cleared = len(self.audio_buffer)
        self.audio_buffer.clear()
        self.record("audio.clear", bytes=bytes_cleared)

    def cancel_active_response(self) -> bool:
        if self.active_response_task is None or self.active_response_task.done():
            self.active_response_task = None
            return False
        self.interrupted = True
        self.active_response_task.cancel()
        self.record("agent.response.cancelled", turn=self.turn_count)
        return True


class SessionManager:
    def __init__(self, max_event_history: int = 50) -> None:
        self._sessions: dict[str, VoiceSession] = {}
        self._lock = asyncio.Lock()
        self._max_event_history = max_event_history

    async def connect(self, session_id: str) -> VoiceSession:
        async with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                session = VoiceSession(
                    session_id=session_id,
                    max_event_history=self._max_event_history,
                )
                self._sessions[session_id] = session
            session.mark_connected()
            return session

    async def disconnect(self, session_id: str) -> None:
        async with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return
            session.cancel_active_response()
            session.clear_audio()
            session.mark_disconnected()

    async def remove(self, session_id: str) -> None:
        async with self._lock:
            session = self._sessions.pop(session_id, None)
            if session is not None:
                session.cancel_active_response()

    async def get(self, session_id: str) -> VoiceSession | None:
        async with self._lock:
            return self._sessions.get(session_id)

    async def count(self) -> int:
        async with self._lock:
            return len(self._sessions)
