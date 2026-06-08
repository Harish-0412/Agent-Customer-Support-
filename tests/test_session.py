import asyncio

from app.session import SessionManager


def test_session_buffers_and_commits_audio() -> None:
    asyncio.run(_test_session_buffers_and_commits_audio())


async def _test_session_buffers_and_commits_audio() -> None:
    manager = SessionManager(max_event_history=5)
    session = await manager.connect("abc")

    session.append_audio(b"hello", sequence=1)
    session.append_audio(b"world", sequence=2)

    assert session.buffered_bytes == 10
    assert session.commit_audio() == b"helloworld"
    assert session.buffered_bytes == 0
    assert session.turn_count == 1


def test_session_cancels_active_response() -> None:
    asyncio.run(_test_session_cancels_active_response())


async def _test_session_cancels_active_response() -> None:
    manager = SessionManager(max_event_history=5)
    session = await manager.connect("abc")

    async def wait_forever() -> None:
        await asyncio.Event().wait()

    task = asyncio.create_task(wait_forever())
    session.active_response_task = task

    assert session.cancel_active_response() is True
    assert session.interrupted is True

    try:
        await task
    except asyncio.CancelledError:
        pass
    else:
        raise AssertionError("Expected active response task to be cancelled.")
