import asyncio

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

        async def broadcast(state: dict[str, object]) -> None:
            pass

        room.start(broadcast)

        assert room.loop_task is None

    asyncio.run(run())


def test_room_cannot_start_two_loops() -> None:
    async def run() -> None:
        room = GameRoom()
        room.connections.add("client_1")

        async def broadcast(state: dict[str, object]) -> None:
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

        async def broadcast(state: dict[str, object]) -> None:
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
        states: list[dict[str, object]] = []

        async def broadcast(state: dict[str, object]) -> None:
            states.append(state)
            room.connections.clear()

        room.start(broadcast)
        task = room.loop_task

        assert task is not None

        try:
            await asyncio.wait_for(task, timeout=2.0)

            assert task.done()
            assert not task.cancelled()
            assert not room.has_players()
            assert len(states) == 1
        finally:
            await room.stop()

    asyncio.run(run())
