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
