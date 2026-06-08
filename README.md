# PS-04 Agentic Customer Support System

Phase 1 implements the voice ingestion layer for a future multi-turn support agent. It proves real-time bidirectional WebSocket transport, per-session audio buffering, deterministic mock transcription, streamed mock agent responses, and barge-in interruption handling.

## What Is Included

- `GET /health` readiness endpoint.
- `WS /ws/voice/{session_id}` bidirectional voice endpoint.
- JSON and binary audio chunk ingestion.
- Session state for voice modality, turn count, connection state, audio buffer, interruption flag, timestamps, and event history.
- Mock STT adapter and mock agent response streamer behind replaceable interfaces.
- CLI test client for local demos.
- Unit and WebSocket integration tests.

The project intentionally does not implement LangGraph, RAG, MCP, n8n, ticketing, or the dashboard yet. Those are later phases.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

## Run The Server

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

## Run The Demo Client

In another terminal:

```powershell
python clients/voice_client.py
```

To prove barge-in behavior:

```powershell
python clients/voice_client.py --interrupt
```

To stream a local audio file as opaque bytes:

```powershell
python clients/voice_client.py --audio-file path\to\sample.webm --chunk-size 4096
```

## WebSocket Protocol

Connect to:

```text
ws://127.0.0.1:8000/ws/voice/{session_id}
```

Inbound JSON messages:

```json
{"type": "session.start", "metadata": {"client": "browser"}}
```

```json
{"type": "audio.chunk", "sequence": 1, "audio": "BASE64_AUDIO_BYTES"}
```

```json
{"type": "audio.commit"}
```

```json
{"type": "interrupt"}
```

```json
{"type": "session.end"}
```

Binary WebSocket frames are also accepted as `audio.chunk` payloads.

Outbound events include:

- `session.ready`
- `session.started`
- `audio.accepted`
- `transcript.partial`
- `transcript.final`
- `agent.response`
- `session.ended`
- `error`

## Run Tests

```powershell
pytest
```
