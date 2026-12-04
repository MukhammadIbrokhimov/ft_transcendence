# mypy: disable-error-code="no-untyped-call"
import asyncio
import json

import pytest
from asgiref.testing import ApplicationCommunicator
from django.contrib.auth.models import AnonymousUser
from django.test import override_settings

from game_server.consumer import GameConsumer
from users.models import Match, User


@pytest.fixture
def player(db: None) -> User:
    return User.objects.create_user(
        username="test_player",
        email="player@example.com",
        display_name="Test Player",
        password="test-password-123",
    )


async def connect_player(
    user: User,
) -> tuple[GameConsumer, ApplicationCommunicator]:
    consumer = GameConsumer()

    communicator = ApplicationCommunicator(
        consumer,
        {
            "type": "websocket",
            "path": "/ws/game/",
            "headers": [],
            "user": user,
        },
    )

    await communicator.send_input({"type": "websocket.connect"})

    response = await communicator.receive_output()
    assert response["type"] == "websocket.accept"

    return consumer, communicator


async def send_message(
    communicator: ApplicationCommunicator,
    message: dict[str, object],
) -> None:
    await communicator.send_input(
        {
            "type": "websocket.receive",
            "text": json.dumps(message),
        }
    )


async def join_game(
    communicator: ApplicationCommunicator,
) -> None:
    await send_message(
        communicator,
        {"type": "join", "mode": "local"},
    )

    response = await communicator.receive_output()
    message = json.loads(response["text"])

    assert message["type"] == "state"


async def receive_end(
    communicator: ApplicationCommunicator,
) -> dict[str, object]:
    async with asyncio.timeout(3):
        while True:
            response = await communicator.receive_output()
            message = json.loads(response["text"])

            if message["type"] == "end":
                return dict(message)


async def disconnect_player(
    communicator: ApplicationCommunicator,
) -> None:
    await communicator.send_input(
        {
            "type": "websocket.disconnect",
            "code": 1000,
        }
    )

    await communicator.wait()


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
def test_game_websocket(player: User) -> None:
    async def run() -> None:
        consumer, communicator = await connect_player(player)

        await join_game(communicator)

        assert consumer.room.has_players()
        assert consumer.room.match_id is not None

        task = consumer.room.loop_task
        assert task is not None
        assert not task.done()

        await disconnect_player(communicator)

        assert not consumer.room.has_players()
        assert consumer.room.loop_task is None
        assert task.done()

    asyncio.run(run())

    match = Match.objects.get()

    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.FORFEIT

    participants = list(match.players.order_by("slot"))

    assert participants[0].user == player
    assert participants[0].is_winner is False
    assert participants[1].is_winner is True


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
def test_game_win_is_saved(player: User) -> None:
    async def run() -> None:
        consumer, communicator = await connect_player(player)

        await join_game(communicator)

        while consumer.room.engine.score.get_winner() is None:
            consumer.room.engine.score.add_point("left")

        message = await receive_end(communicator)

        assert message["winner"] == "left"
        assert message["reason"] == "win"
        assert consumer.room.finished

        await disconnect_player(communicator)

    asyncio.run(run())

    match = Match.objects.get()

    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.SCORE

    participants = list(match.players.order_by("slot"))

    assert participants[0].is_winner is True
    assert participants[1].is_winner is False
    assert participants[0].score > participants[1].score


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
def test_leave_game_saves_forfeit(player: User) -> None:
    async def run() -> None:
        consumer, communicator = await connect_player(player)

        await join_game(communicator)

        await send_message(communicator, {"type": "leave"})

        message = await receive_end(communicator)

        assert message["reason"] == "forfeit"
        assert message["winner"] == "right"
        assert consumer.room.finished
        assert not consumer.room.has_players()
        assert consumer.room.loop_task is None

        await disconnect_player(communicator)

    asyncio.run(run())

    match = Match.objects.get()

    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.FORFEIT

    participants = list(match.players.order_by("slot"))

    assert participants[0].is_winner is False
    assert participants[1].is_winner is True


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
def test_duplicate_join_creates_only_one_match(
    player: User,
) -> None:
    async def run() -> None:
        consumer, communicator = await connect_player(player)

        await join_game(communicator)

        match_id = consumer.room.match_id

        await send_message(
            communicator,
            {"type": "join", "mode": "local"},
        )

        await send_message(communicator, {"type": "leave"})

        await receive_end(communicator)

        assert consumer.room.match_id == match_id

        await disconnect_player(communicator)

    asyncio.run(run())

    assert Match.objects.count() == 1
    assert Match.objects.get().status == Match.Status.FINISHED


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
def test_disconnect_without_join(player: User) -> None:
    async def run() -> None:
        consumer, communicator = await connect_player(player)

        await disconnect_player(communicator)

        assert consumer.room.match_id is None
        assert consumer.room.loop_task is None

    asyncio.run(run())

    assert Match.objects.count() == 0


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
def test_anonymous_websocket_rejected() -> None:
    async def run() -> None:
        consumer = GameConsumer()

        communicator = ApplicationCommunicator(
            consumer,
            {
                "type": "websocket",
                "path": "/ws/game/",
                "headers": [],
                "user": AnonymousUser(),
            },
        )

        await communicator.send_input({"type": "websocket.connect"})

        response = await communicator.receive_output()

        assert response["type"] == "websocket.close"
        assert not hasattr(consumer, "room")

        await disconnect_player(communicator)

    asyncio.run(run())


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
def test_win_takes_priority_over_forfeit(player: User) -> None:
    async def run() -> None:
        consumer, communicator = await connect_player(player)

        await join_game(communicator)

        while consumer.room.engine.score.get_winner() is None:
            consumer.room.engine.score.add_point("left")

        consumer.room.engine.game_over = True

        await consumer.finish_room(
            "right",
            "forfeit",
            notify=True,
        )

        message = await receive_end(communicator)

        assert message["reason"] == "win"
        assert message["winner"] == "left"
        assert consumer.room.finished
        assert consumer.room.loop_task is None

        await disconnect_player(communicator)

    asyncio.run(run())

    match = Match.objects.get()

    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.SCORE

    participants = list(match.players.order_by("slot"))

    assert participants[0].is_winner is True
    assert participants[1].is_winner is False


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "invalid_frame",
    [
        {"text": "not json"},
        {"bytes": b"invalid binary frame"},
    ],
)
def test_invalid_frame_does_not_break_room_cleanup(
    player: User,
    invalid_frame: dict[str, object],
) -> None:
    async def run() -> None:
        consumer, communicator = await connect_player(player)

        await join_game(communicator)

        task = consumer.room.loop_task
        assert task is not None

        await communicator.send_input(
            {
                "type": "websocket.receive",
                **invalid_frame,
            }
        )

        await disconnect_player(communicator)

        assert consumer.room.finished
        assert not consumer.room.has_players()
        assert consumer.room.loop_task is None
        assert task.done()

    asyncio.run(run())

    match = Match.objects.get()

    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.FORFEIT


@pytest.fixture
def opponent(db: None) -> User:
    return User.objects.create_user(
        username="opponent",
        email="opponent@example.com",
        display_name="Opponent",
        password="test-password-123",
    )


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
def test_online_matchmaking(
    player: User,
    opponent: User,
) -> None:
    async def run() -> None:
        left, left_socket = await connect_player(player)
        right, right_socket = await connect_player(opponent)

        await send_message(
            left_socket,
            {"type": "join", "mode": "online"},
        )

        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}
        assert left.waiting
        assert left.room.match_id is None

        await send_message(
            right_socket,
            {"type": "join", "mode": "online"},
        )

        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == {
            "type": "matched",
            "side": "left",
        }

        response = await right_socket.receive_output()
        assert json.loads(response["text"]) == {
            "type": "matched",
            "side": "right",
        }

        assert left.room is right.room
        assert left.room.has_players()
        assert left.room.match_id is not None
        assert not left.waiting

        left_response = await left_socket.receive_output()
        right_response = await right_socket.receive_output()

        left_state = json.loads(left_response["text"])
        right_state = json.loads(right_response["text"])

        assert left_state["type"] == "state"
        assert left_state == right_state

        # The left player must not control the right paddle.
        await send_message(
            left_socket,
            {"type": "input", "left": 1, "right": -1},
        )

        async with asyncio.timeout(3):
            while left.room.get_inputs() != (1, 0):
                await asyncio.sleep(0.01)

        # The right player must not control the left paddle.
        await send_message(
            right_socket,
            {"type": "input", "left": -1, "right": 1},
        )

        async with asyncio.timeout(3):
            while right.room.get_inputs() != (1, 1):
                await asyncio.sleep(0.01)

        # Releasing the left paddle must not affect the right.
        await send_message(
            left_socket,
            {"type": "input", "left": 0, "right": 0},
        )

        async with asyncio.timeout(3):
            while left.room.get_inputs() != (0, 1):
                await asyncio.sleep(0.01)

        await disconnect_player(left_socket)

        message = await receive_end(right_socket)

        assert message["winner"] == "right"
        assert message["reason"] == "forfeit"
        assert right.room.finished
        assert right.room.loop_task is None

        await disconnect_player(right_socket)

    asyncio.run(run())

    match = Match.objects.get()

    assert match.play_mode == Match.PlayMode.ONLINE
    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.FORFEIT

    participants = list(match.players.order_by("slot"))

    assert participants[0].user == player
    assert participants[1].user == opponent
    assert participants[0].is_winner is False
    assert participants[1].is_winner is True


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
def test_online_waiting_disconnect(
    player: User,
    opponent: User,
) -> None:
    async def run() -> None:
        first, first_socket = await connect_player(player)

        await send_message(
            first_socket,
            {"type": "join", "mode": "online"},
        )

        response = await first_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}
        assert first.waiting

        await disconnect_player(first_socket)

        assert not first.waiting
        assert len(GameConsumer.matchmaking) == 0
        assert not GameConsumer.waiting_consumers

        second, second_socket = await connect_player(opponent)

        await send_message(
            second_socket,
            {"type": "join", "mode": "online"},
        )

        response = await second_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}
        assert second.waiting
        assert second.room.match_id is None

        await disconnect_player(second_socket)

        assert len(GameConsumer.matchmaking) == 0
        assert not GameConsumer.waiting_consumers

    asyncio.run(run())

    assert Match.objects.count() == 0


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
def test_online_win_is_saved(
    player: User,
    opponent: User,
) -> None:
    async def run() -> None:
        left, left_socket = await connect_player(player)
        right, right_socket = await connect_player(opponent)

        await send_message(
            left_socket,
            {"type": "join", "mode": "online"},
        )
        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}

        await send_message(
            right_socket,
            {"type": "join", "mode": "online"},
        )

        response = await left_socket.receive_output()
        assert json.loads(response["text"])["type"] == "matched"

        response = await right_socket.receive_output()
        assert json.loads(response["text"])["type"] == "matched"

        assert left.room is right.room

        while left.room.engine.score.get_winner() is None:
            left.room.engine.score.add_point("left")

        left_end = await receive_end(left_socket)
        right_end = await receive_end(right_socket)

        assert left_end == right_end
        assert left_end["winner"] == "left"
        assert left_end["reason"] == "win"

        assert left.room.finished
        assert not left.room.has_players()
        assert left.room.loop_task is None

        await disconnect_player(left_socket)
        await disconnect_player(right_socket)

    asyncio.run(run())

    match = Match.objects.get()

    assert match.play_mode == Match.PlayMode.ONLINE
    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.SCORE

    participants = list(match.players.order_by("slot"))

    assert participants[0].user == player
    assert participants[1].user == opponent
    assert participants[0].is_winner is True
    assert participants[1].is_winner is False
    assert participants[0].score > participants[1].score


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
def test_online_concurrent_disconnects(
    player: User,
    opponent: User,
) -> None:
    async def run() -> None:
        left, left_socket = await connect_player(player)
        right, right_socket = await connect_player(opponent)

        await send_message(
            left_socket,
            {"type": "join", "mode": "online"},
        )

        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}

        await send_message(
            right_socket,
            {"type": "join", "mode": "online"},
        )

        response = await left_socket.receive_output()
        assert json.loads(response["text"])["type"] == "matched"

        response = await right_socket.receive_output()
        assert json.loads(response["text"])["type"] == "matched"

        assert left.room is right.room

        await asyncio.gather(
            disconnect_player(left_socket),
            disconnect_player(right_socket),
        )

        assert left.room.finished
        assert not left.room.connections
        assert not left.room.senders
        assert left.room.loop_task is None
        assert len(GameConsumer.matchmaking) == 0
        assert not GameConsumer.waiting_consumers

    asyncio.run(run())

    assert Match.objects.count() == 1

    match = Match.objects.get()

    assert match.play_mode == Match.PlayMode.ONLINE
    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.FORFEIT
    assert match.players.filter(is_winner=True).count() == 1
