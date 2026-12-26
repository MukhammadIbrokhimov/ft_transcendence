import asyncio

import pytest

from game_engine.state import GameState
from game_server.room import GameRoom


def test_initial_room_state() -> None:
    room = GameRoom()

    assert room.get_inputs() == (0, 0)
    assert not room.has_players()
    assert room.loop_task is None


def test_set_inputs() -> None:
    room = GameRoom()

    room.set_inputs(-1, 1)

    assert room.get_inputs() == (-1, 1)


def test_ai_room_reserves_right_paddle_for_the_bot() -> None:
    room = GameRoom(versus_ai=True)
    room.set_inputs(left=0, right=-1)

    room.set_local_inputs(left=1, right=1)

    assert room.get_inputs() == (1, -1)


def test_input_clamping() -> None:
    room = GameRoom()

    room.set_inputs(-10, 10)

    assert room.get_inputs() == (-1, 1)


def test_room_connections() -> None:
    room = GameRoom()

    assert not room.has_players()

    room.connections.add("client_1")
    assert room.has_players()

    room.connections.remove("client_1")
    assert not room.has_players()


def test_rooms_are_independent() -> None:
    room1 = GameRoom()
    room2 = GameRoom()

    room1.set_inputs(-1, 1)

    assert room2.get_inputs() == (0, 0)
    assert room1.engine is not room2.engine


def test_empty_room_cannot_start() -> None:
    async def run() -> None:
        room = GameRoom()

        async def broadcast(state: GameState) -> None:
            pass

        room.start(broadcast)

        assert room.loop_task is None

    asyncio.run(run())


def test_room_cannot_start_two_loops() -> None:
    async def run() -> None:
        room = GameRoom()
        room.connections.add("client_1")

        async def broadcast(state: GameState) -> None:
            pass

        room.start(broadcast)
        first_task = room.loop_task

        try:
            assert first_task is not None

            room.start(broadcast)

            assert room.loop_task is first_task
        finally:
            await room.stop()

    asyncio.run(run())


def test_room_stops_game_loop() -> None:
    async def run() -> None:
        room = GameRoom()
        room.connections.add("client_1")
        broadcast_started = asyncio.Event()

        async def broadcast(state: GameState) -> None:
            broadcast_started.set()

        room.start(broadcast)
        task = room.loop_task

        assert task is not None

        try:
            await asyncio.wait_for(
                broadcast_started.wait(),
                timeout=2.0,
            )
        finally:
            await room.stop()

        assert task.done()
        assert task.cancelled()
        assert room.loop_task is None

    asyncio.run(run())


def test_loop_stops_after_last_connection_leaves() -> None:
    async def run() -> None:
        room = GameRoom()
        room.connections.add("client_1")
        states: list[GameState] = []

        async def broadcast(state: GameState) -> None:
            states.append(state)
            room.connections.clear()

        room.start(broadcast)
        task = room.loop_task

        assert task is not None

        try:
            await asyncio.wait_for(task, timeout=2.0)

            assert task.done()
            assert not task.cancelled()
            assert room.loop_task is None
            assert not room.has_players()
            assert len(states) == 1
        finally:
            await room.stop()

    asyncio.run(run())


def test_loop_can_request_its_own_stop() -> None:
    async def run() -> None:
        room = GameRoom()
        room.connections.add("client_1")
        broadcasts = 0

        async def broadcast(state: GameState) -> None:
            nonlocal broadcasts
            broadcasts += 1
            await room.stop()
            assert room.loop_task is asyncio.current_task()

            room.start(broadcast)
            assert room.loop_task is asyncio.current_task()

        room.start(broadcast)
        task = room.loop_task
        assert task is not None

        await asyncio.wait_for(task, timeout=2.0)

        assert broadcasts == 1
        assert not task.cancelled()
        assert room.loop_task is None

    asyncio.run(run())


@pytest.mark.parametrize("stop_after_failure", [False, True])
def test_failed_loop_is_logged_and_released(
    caplog: pytest.LogCaptureFixture, stop_after_failure: bool
) -> None:
    failure = RuntimeError("Broadcast failed")

    async def run() -> None:
        room = GameRoom()
        room.connections.add("client_1")
        room.match_id = 42
        stop_task: asyncio.Task[None] | None = None

        async def broadcast(state: GameState) -> None:
            nonlocal stop_task
            if stop_after_failure:
                # Let stop see the failed task before the room's done callback runs.
                stop_task = asyncio.create_task(room.stop())
            raise failure

        room.start(broadcast)
        task = room.loop_task
        assert task is not None

        done, _ = await asyncio.wait((task,), timeout=2.0)
        assert task in done
        if stop_task is not None:
            await asyncio.wait_for(stop_task, timeout=2.0)

        assert room.loop_task is None

    asyncio.run(run())

    records = [record for record in caplog.records if record.name == "game_server.room"]
    assert len(records) == 1
    assert records[0].getMessage() == "Game loop failed for match 42"
    assert records[0].exc_info is not None
    assert records[0].exc_info[1] is failure


def test_failed_loop_does_not_clear_replacement_task(caplog: pytest.LogCaptureFixture) -> None:
    async def run() -> None:
        room = GameRoom()
        room.connections.add("client_1")

        async def broadcast(state: GameState) -> None:
            pass

        async def fail(state: GameState) -> None:
            asyncio.get_running_loop().call_soon(room.start, broadcast)
            raise RuntimeError("Broadcast failed")

        room.start(fail)
        failed_task = room.loop_task
        assert failed_task is not None

        done, _ = await asyncio.wait((failed_task,), timeout=2.0)
        assert failed_task in done

        replacement = room.loop_task
        assert replacement is not None
        assert replacement is not failed_task
        assert not replacement.done()

        await room.stop()
        assert room.loop_task is None

    asyncio.run(run())

    assert "Broadcast failed" in caplog.text


def test_cancelled_stop_waiter_does_not_cancel_loop_cleanup() -> None:
    async def run() -> None:
        room = GameRoom()
        room.connections.add("client_1")
        broadcast_started = asyncio.Event()
        cleanup_started = asyncio.Event()
        allow_cleanup = asyncio.Event()

        async def broadcast(state: GameState) -> None:
            broadcast_started.set()
            try:
                await asyncio.Future()
            finally:
                cleanup_started.set()
                await allow_cleanup.wait()

        room.start(broadcast)
        loop_task = room.loop_task
        assert loop_task is not None
        await asyncio.wait_for(broadcast_started.wait(), timeout=2.0)

        stop_waiter = asyncio.create_task(room.stop())
        await asyncio.wait_for(cleanup_started.wait(), timeout=2.0)
        second_waiter = asyncio.create_task(room.stop())

        try:
            stop_waiter.cancel()
            with pytest.raises(asyncio.CancelledError):
                await stop_waiter

            assert loop_task.cancelling() == 1
            assert not loop_task.done()
            assert room.loop_task is loop_task
        finally:
            allow_cleanup.set()
            await asyncio.wait_for(second_waiter, timeout=2.0)

        assert loop_task.cancelled()
        assert room.loop_task is None

    asyncio.run(run())
