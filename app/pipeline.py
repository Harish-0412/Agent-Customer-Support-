from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True)
class TranscriptResult:
    text: str
    confidence: float
    audio_bytes: int


class SpeechToTextAdapter:
    async def transcribe(self, audio: bytes, *, session_id: str, turn: int) -> TranscriptResult:
        raise NotImplementedError


class MockSpeechToTextAdapter(SpeechToTextAdapter):
    async def transcribe(self, audio: bytes, *, session_id: str, turn: int) -> TranscriptResult:
        await asyncio.sleep(0)
        return TranscriptResult(
            text=f"Mock transcript for session {session_id}, turn {turn}: received {len(audio)} audio bytes.",
            confidence=1.0,
            audio_bytes=len(audio),
        )


class AgentResponseStreamer:
    async def stream(self, transcript: str, *, session_id: str, turn: int) -> AsyncIterator[str]:
        raise NotImplementedError


class MockAgentResponseStreamer(AgentResponseStreamer):
    def __init__(self, token_delay_seconds: float = 0.02) -> None:
        self._token_delay_seconds = token_delay_seconds

    async def stream(self, transcript: str, *, session_id: str, turn: int) -> AsyncIterator[str]:
        response = (
            "Phase 1 voice ingestion is online. "
            f"I heard turn {turn} for session {session_id}. "
            "The next phases can replace this mock response with LangGraph."
        )
        for token in response.split(" "):
            await asyncio.sleep(self._token_delay_seconds)
            yield token
