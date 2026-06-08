import base64
import json

from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_voice_websocket_stream_and_end() -> None:
    client = TestClient(app)

    with client.websocket_connect("/ws/voice/test-session") as websocket:
        assert websocket.receive_json()["type"] == "session.ready"

        websocket.send_json({"type": "session.start"})
        assert websocket.receive_json()["type"] == "session.started"

        websocket.send_json(
            {
                "type": "audio.chunk",
                "sequence": 1,
                "audio": base64.b64encode(b"12345").decode("ascii"),
            }
        )
        assert websocket.receive_json()["type"] == "audio.accepted"
        assert websocket.receive_json()["type"] == "transcript.partial"

        websocket.send_bytes(b"67890")
        assert websocket.receive_json()["type"] == "audio.accepted"
        assert websocket.receive_json()["type"] == "transcript.partial"

        websocket.send_json({"type": "audio.commit"})
        final = websocket.receive_json()
        assert final["type"] == "transcript.final"
        assert final["bytes_received"] == 10

        events = []
        while True:
            event = websocket.receive_json()
            events.append(event)
            if event["type"] == "agent.response" and event.get("status") == "complete":
                break

        assert any(event.get("text") == "Phase" for event in events)

        websocket.send_json({"type": "session.end"})
        assert websocket.receive_json()["type"] == "session.ended"


def test_voice_websocket_interrupts_response_stream() -> None:
    client = TestClient(app)

    with client.websocket_connect("/ws/voice/interrupt-session") as websocket:
        websocket.receive_json()
        websocket.send_json({"type": "session.start"})
        websocket.receive_json()
        websocket.send_json(
            {
                "type": "audio.chunk",
                "audio": base64.b64encode(b"interruption-test").decode("ascii"),
            }
        )
        websocket.receive_json()
        websocket.receive_json()
        websocket.send_json({"type": "audio.commit"})
        assert websocket.receive_json()["type"] == "transcript.final"

        websocket.send_json({"type": "interrupt"})

        interrupted = None
        for _ in range(5):
            event = websocket.receive_json()
            if event["type"] == "agent.response" and event.get("status") == "interrupted":
                interrupted = event
                break

        assert interrupted is not None
        assert interrupted["status"] == "interrupted"


def test_invalid_message_returns_error() -> None:
    client = TestClient(app)

    with client.websocket_connect("/ws/voice/error-session") as websocket:
        websocket.receive_json()
        websocket.send_text(json.dumps({"type": "audio.chunk", "audio": "not-base64"}))
        event = websocket.receive_json()

        assert event["type"] == "error"
        assert event["status"] == "error"
