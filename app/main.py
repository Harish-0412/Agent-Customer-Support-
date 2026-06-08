from __future__ import annotations

import asyncio
import base64
import binascii
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.pipeline import MockAgentResponseStreamer, MockSpeechToTextAdapter
from app.protocol import ClientMessage, HealthResponse, InboundType, OutboundType, ServerMessage
from app.session import SessionManager, VoiceSession


settings = get_settings()
session_manager = SessionManager(max_event_history=settings.max_event_history)
stt_adapter = MockSpeechToTextAdapter()
response_streamer = MockAgentResponseStreamer(
    token_delay_seconds=settings.mock_response_token_delay_seconds
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = settings
    app.state.session_manager = session_manager
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", service=settings.app_name, environment=settings.app_env)


@app.websocket("/ws/voice/{session_id}")
async def voice_websocket(websocket: WebSocket, session_id: str) -> None:
    await websocket.accept()
    session = await session_manager.connect(session_id)
    send_lock = asyncio.Lock()

    async def send(message: ServerMessage) -> None:
        async with send_lock:
            await websocket.send_json(message.model_dump(mode="json", exclude_none=True))

    await send(ServerMessage(type=OutboundType.SESSION_READY, session_id=session_id))

    try:
        while True:
            raw_message = await websocket.receive()

            if raw_message["type"] == "websocket.disconnect":
                break

            if raw_message.get("bytes") is not None:
                await handle_audio_bytes(raw_message["bytes"], session, send)
                continue

            text = raw_message.get("text")
            if text is None:
                await send_error(send, session_id, "Unsupported WebSocket frame.")
                continue

            try:
                message = ClientMessage.model_validate_json(text)
            except ValidationError as exc:
                await send_error(send, session_id, "Invalid message payload.", {"details": exc.errors()})
                continue

            should_close = await handle_client_message(message, session, send)
            if should_close:
                break
    except WebSocketDisconnect:
        pass
    finally:
        session.cancel_active_response()
        with suppress(asyncio.CancelledError):
            if session.active_response_task is not None:
                await session.active_response_task
        await session_manager.disconnect(session_id)


async def handle_client_message(
    message: ClientMessage,
    session: VoiceSession,
    send,
) -> bool:
    if message.type == InboundType.SESSION_START:
        session.record("session.start", metadata=message.metadata)
        await send(ServerMessage(type=OutboundType.SESSION_STARTED, session_id=session.session_id))
        return False

    if message.type == InboundType.AUDIO_CHUNK:
        if message.audio is None:
            await send_error(send, session.session_id, "audio.chunk requires a base64 audio field.")
            return False
        try:
            audio = base64.b64decode(message.audio, validate=True)
        except (binascii.Error, ValueError):
            await send_error(send, session.session_id, "audio.chunk audio must be valid base64.")
            return False
        await handle_audio_bytes(audio, session, send, sequence=message.sequence)
        return False

    if message.type == InboundType.AUDIO_COMMIT:
        await handle_audio_commit(session, send)
        return False

    if message.type == InboundType.INTERRUPT:
        session.cancel_active_response()
        session.clear_audio()
        await send(
            ServerMessage(
                type=OutboundType.AGENT_RESPONSE,
                session_id=session.session_id,
                status="interrupted",
                turn=session.turn_count,
                reason="Client requested interruption.",
            )
        )
        return False

    if message.type == InboundType.SESSION_END:
        session.cancel_active_response()
        await send(ServerMessage(type=OutboundType.SESSION_ENDED, session_id=session.session_id))
        return True

    await send_error(send, session.session_id, "Unsupported message type.")
    return False


async def handle_audio_bytes(
    audio: bytes,
    session: VoiceSession,
    send,
    sequence: int | None = None,
) -> None:
    if len(audio) == 0:
        await send_error(send, session.session_id, "Audio chunk cannot be empty.")
        return
    if len(audio) > settings.max_audio_chunk_bytes:
        await send_error(
            send,
            session.session_id,
            f"Audio chunk exceeds {settings.max_audio_chunk_bytes} bytes.",
        )
        return

    total_bytes = session.append_audio(audio, sequence=sequence)
    await send(
        ServerMessage(
            type=OutboundType.AUDIO_ACCEPTED,
            session_id=session.session_id,
            sequence=sequence,
            bytes_received=total_bytes,
        )
    )
    await send(
        ServerMessage(
            type=OutboundType.TRANSCRIPT_PARTIAL,
            session_id=session.session_id,
            text=f"Buffered {total_bytes} audio bytes...",
            sequence=sequence,
            bytes_received=total_bytes,
        )
    )


async def handle_audio_commit(session: VoiceSession, send) -> None:
    if session.buffered_bytes == 0:
        await send_error(send, session.session_id, "Cannot commit without buffered audio.")
        return

    session.cancel_active_response()
    audio = session.commit_audio()
    transcript = await stt_adapter.transcribe(
        audio,
        session_id=session.session_id,
        turn=session.turn_count,
    )
    await send(
        ServerMessage(
            type=OutboundType.TRANSCRIPT_FINAL,
            session_id=session.session_id,
            turn=session.turn_count,
            text=transcript.text,
            bytes_received=transcript.audio_bytes,
            metadata={"confidence": transcript.confidence},
        )
    )

    session.active_response_task = asyncio.create_task(
        stream_agent_response(session, transcript.text, send)
    )


async def stream_agent_response(session: VoiceSession, transcript: str, send) -> None:
    try:
        async for token in response_streamer.stream(
            transcript,
            session_id=session.session_id,
            turn=session.turn_count,
        ):
            await send(
                ServerMessage(
                    type=OutboundType.AGENT_RESPONSE,
                    session_id=session.session_id,
                    turn=session.turn_count,
                    text=token,
                    metadata={"streaming": True},
                )
            )
        await send(
            ServerMessage(
                type=OutboundType.AGENT_RESPONSE,
                session_id=session.session_id,
                turn=session.turn_count,
                status="complete",
                metadata={"streaming": False},
            )
        )
    except asyncio.CancelledError:
        session.record("agent.response.stream_cancelled", turn=session.turn_count)
        raise


async def send_error(send, session_id: str, reason: str, metadata: dict[str, Any] | None = None) -> None:
    await send(
        ServerMessage(
            type=OutboundType.ERROR,
            session_id=session_id,
            status="error",
            reason=reason,
            metadata=metadata or {},
        )
    )
