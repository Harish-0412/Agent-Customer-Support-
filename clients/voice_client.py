from __future__ import annotations

import argparse
import asyncio
import base64
import json
from pathlib import Path
from uuid import uuid4

import websockets


def make_dummy_audio(size: int) -> bytes:
    return bytes((index % 255 for index in range(size)))


async def send_json(websocket, payload: dict) -> None:
    await websocket.send(json.dumps(payload))


async def receive_until(websocket, stop_status: str = "complete") -> None:
    async for message in websocket:
        event = json.loads(message)
        print(event)
        if event.get("type") == "agent.response" and event.get("status") == stop_status:
            return


async def run_client(args: argparse.Namespace) -> None:
    session_id = args.session_id or f"demo-{uuid4().hex[:8]}"
    uri = f"{args.url.rstrip('/')}/ws/voice/{session_id}".replace("http://", "ws://").replace(
        "https://", "wss://"
    )

    if args.audio_file:
        audio = Path(args.audio_file).read_bytes()
    else:
        audio = make_dummy_audio(args.dummy_bytes)

    async with websockets.connect(uri) as websocket:
        print(json.loads(await websocket.recv()))
        await send_json(websocket, {"type": "session.start", "metadata": {"client": "cli"}})
        print(json.loads(await websocket.recv()))

        for sequence, start in enumerate(range(0, len(audio), args.chunk_size), start=1):
            chunk = audio[start : start + args.chunk_size]
            await send_json(
                websocket,
                {
                    "type": "audio.chunk",
                    "sequence": sequence,
                    "audio": base64.b64encode(chunk).decode("ascii"),
                },
            )
            print(json.loads(await websocket.recv()))
            print(json.loads(await websocket.recv()))

        await send_json(websocket, {"type": "audio.commit"})

        if args.interrupt:
            print(json.loads(await websocket.recv()))
            print(json.loads(await websocket.recv()))
            await send_json(websocket, {"type": "interrupt"})
            await receive_until(websocket, stop_status="interrupted")
        else:
            await receive_until(websocket)

        await send_json(websocket, {"type": "session.end"})
        print(json.loads(await websocket.recv()))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Stream demo audio chunks to the voice ingestion WebSocket.")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--session-id", default=None)
    parser.add_argument("--audio-file", default=None)
    parser.add_argument("--dummy-bytes", type=int, default=4096)
    parser.add_argument("--chunk-size", type=int, default=1024)
    parser.add_argument("--interrupt", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    asyncio.run(run_client(parse_args()))
