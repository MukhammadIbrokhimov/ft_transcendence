# mypy: disable-error-code="no-untyped-call"
import asyncio
import json
from collections.abc import Callable
from math import hypot
from typing import cast

import pytest
from asgiref.testing import ApplicationCommunicator
from django.contrib.auth.models import AnonymousUser
from django.db import OperationalError
from django.test import override_settings

from game_engine.ai import PongAI
from game_engine.settings import DEFAULT_SETTINGS, GameSettings
from game_engine.state import GameState, Player
from game_server.consumer import GameConsumer
from game_server.matchmaking import MatchmakingQueue, WaitingPlayer
from game_server.messages import MAX_INPUT_SEQ, InputAck, ServerMessage, StateMessage
from users.models import Achievement, Match, MatchPlayer, PlayerStats, Tournament, User
from users.services import finish_match
from users.tournaments import join_tournament, start_tournament

CUSTOM_SETTINGS: dict[str, object] = {
    "ball_speed": 8,
    "paddle_height": 150,
    "power_ups": True,
    "map": "wide",
}
CUSTOM_GAME_SETTINGS = GameSettings(
    width=960,
    height=480,
    ball_speed=8.0,
    paddle_height=150,
    power_ups=True,
    map="wide",
)


@pytest.fixture
def player(db: None) -> User:
    Achievement.objects.get_or_create(
        code="first_win",
        defaults={
            "name": "First Victory",
            "description": "Win your first online match.",
        },
    )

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
    assert "state_seq" not in message
    assert "input_ack" not in message
    assert message["state"]["settings"] == DEFAULT_SETTINGS.to_state()


async def receive_end(
    communicator: ApplicationCommunicator,
) -> dict[str, object]:
    async with asyncio.timeout(3):
        while True:
            response = await communicator.receive_output()
            message = json.loads(response["text"])

            if message["type"] == "end":
                return dict(message)


def matched_message(side: Player, match_id: int | None) -> dict[str, object]:
    assert match_id is not None
    return {"type": "matched", "side": side, "match_id": match_id}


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
@pytest.mark.parametrize("winner", ["left", "right"])
def test_ai_match_uses_local_inputs_and_saves_result(
    player: User, monkeypatch: pytest.MonkeyPatch, winner: Player
) -> None:
    def hold_up(_ai: PongAI, _now: float, _observe: Callable[[], GameState]) -> int:
        return -1

    monkeypatch.setattr(PongAI, "get_direction", hold_up)

    async def run() -> None:
        consumer, socket = await connect_player(player)
        try:
            await send_message(socket, {"type": "join", "mode": "ai", "settings": CUSTOM_SETTINGS})
            initial = cast(StateMessage, json.loads((await socket.receive_output())["text"]))
            assert initial["type"] == "state"
            assert "state_seq" not in initial
            assert "input_ack" not in initial
            assert initial["state"]["settings"] == CUSTOM_GAME_SETTINGS.to_state()

            room = consumer.room
            task = room.loop_task
            assert room.ai is not None
            assert task is not None
            paddle_center_y = (
                CUSTOM_GAME_SETTINGS.height - CUSTOM_GAME_SETTINGS.paddle_height
            ) // 2
            assert initial["state"]["left_paddle"]["y"] == paddle_center_y
            assert (
                initial["state"]["right_paddle"]["y"]
                == paddle_center_y - CUSTOM_GAME_SETTINGS.paddle_speed
            )

            await send_message(socket, {"type": "join", "mode": "local"})
            await send_message(socket, {"type": "input", "left": 1, "right": 1})

            async with asyncio.timeout(2):
                while True:
                    message = cast(
                        StateMessage, json.loads((await socket.receive_output())["text"])
                    )
                    assert message["type"] == "state"
                    if message["state"]["left_paddle"]["y"] > paddle_center_y:
                        assert (
                            message["state"]["right_paddle"]["y"]
                            < initial["state"]["right_paddle"]["y"]
                        )
                        break

            assert consumer.room is room
            assert room.loop_task is task
            assert room.get_inputs() == (1, -1)

            while room.engine.score.get_winner() is None:
                room.engine.score.add_point(winner)

            end = await receive_end(socket)
            assert end["winner"] == winner
            assert end["reason"] == "win"
            await asyncio.wait_for(task, timeout=1)
            assert room.finished
        finally:
            await disconnect_player(socket)

        assert room.loop_task is None

    asyncio.run(run())

    match = Match.objects.get()
    assert match.play_mode == Match.PlayMode.LOCAL
    assert match.game_mode == Match.GameMode.SINGLE_PLAYER
    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.SCORE

    human, ai = match.players.order_by("slot")
    assert human.player_type == MatchPlayer.PlayerType.USER
    assert human.user == player
    assert human.is_winner == (winner == "left")
    assert ai.player_type == MatchPlayer.PlayerType.AI
    assert ai.user_id is None
    assert ai.guest_name is None
    assert ai.is_winner == (winner == "right")
    assert not PlayerStats.objects.filter(user=player).exists()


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
@pytest.mark.parametrize("closed_during", ["state", "end"])
def test_local_win_survives_closed_socket_during_finish(
    player: User,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    closed_during: str,
) -> None:
    loop_errors: list[dict[str, object]] = []

    async def run() -> None:
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _loop, context: loop_errors.append(context))
        consumer, socket = await connect_player(player)
        send_json = consumer.send_json
        closing_send = asyncio.Event()

        async def send_with_disconnect(message: ServerMessage) -> None:
            terminal_state = message["type"] == "state" and message["state"]["game_over"]
            if message["type"] == closed_during and (terminal_state or closed_during == "end"):
                await socket.send_input({"type": "websocket.disconnect", "code": 1006})
                closing_send.set()
                raise OSError(f"Socket closed during the final {closed_during} send")
            await send_json(message)

        monkeypatch.setattr(consumer, "send_json", send_with_disconnect)
        await join_game(socket)

        while consumer.room.engine.score.get_winner() is None:
            consumer.room.engine.score.add_point("left")

        async with asyncio.timeout(3):
            await closing_send.wait()
            await socket.future

        assert consumer.room.finished
        assert not consumer.room.connections
        assert not consumer.room.senders
        assert consumer.room.loop_task is None

    asyncio.run(run())

    assert not loop_errors
    assert not any(entry.name == "game_server.room" for entry in caplog.records)
    match = Match.objects.get()
    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.SCORE
    assert match.players.get(is_winner=True).user == player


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
            {"type": "join", "mode": "online", "settings": {}},
        )

        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("left", left.room.match_id)

        response = await right_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("right", right.room.match_id)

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
        assert left_state["state"]["settings"] == DEFAULT_SETTINGS.to_state()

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

        await send_message(left_socket, {"type": "leave"})
        message = await receive_end(right_socket)

        assert message["winner"] == "right"
        assert message["reason"] == "forfeit"
        assert right.room.finished
        assert right.room.loop_task is None

        await disconnect_player(left_socket)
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


@pytest.fixture
def isolated_matchmaking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(GameConsumer, "matchmaking", MatchmakingQueue())
    monkeypatch.setattr(GameConsumer, "matchmaking_lock", asyncio.Lock())
    monkeypatch.setattr(GameConsumer, "waiting_consumers", {})
    monkeypatch.setattr(GameConsumer, "active_user_ids", set())
    monkeypatch.setattr(GameConsumer, "online_rooms", {})
    monkeypatch.setattr(GameConsumer, "tournament_waiting", {})


@pytest.mark.usefixtures("isolated_matchmaking")
def test_invalid_settings_send_waits_for_matchmaking_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        consumer = GameConsumer()
        consumer.channel_name = "waiting_channel"
        consumer.waiting = True
        consumer.waiting_match_id = None
        player = WaitingPlayer(user=User(id=1), channel_name=consumer.channel_name)
        assert GameConsumer.matchmaking.join(player) == "queued"
        GameConsumer.waiting_consumers[consumer.channel_name] = consumer

        async def closed_send(message: ServerMessage) -> None:
            assert message == {"type": "error", "code": "invalid_settings"}
            raise OSError("Socket closed during settings error")

        monkeypatch.setattr(consumer, "send_json", closed_send)
        async with GameConsumer.matchmaking_lock:
            request = asyncio.create_task(
                consumer.receive_json({"type": "join", "mode": "online", "settings": None})
            )
            await asyncio.sleep(0)
            assert not request.done()
            assert consumer.channel_name in GameConsumer.waiting_consumers
            assert len(GameConsumer.matchmaking) == 1

        await asyncio.wait_for(request, timeout=1)
        assert not consumer.waiting
        assert not GameConsumer.waiting_consumers
        assert len(GameConsumer.matchmaking) == 0

    asyncio.run(run())


async def connect_online_match(
    player: User,
    opponent: User,
) -> tuple[
    tuple[GameConsumer, ApplicationCommunicator], tuple[GameConsumer, ApplicationCommunicator]
]:
    left, left_socket = await connect_player(player)
    right, right_socket = await connect_player(opponent)
    join: dict[str, object] = {"type": "join", "mode": "online"}
    await send_message(left_socket, join)
    response = await left_socket.receive_output()
    assert json.loads(response["text"]) == {"type": "waiting"}
    await send_message(right_socket, join)
    response = await left_socket.receive_output()
    assert json.loads(response["text"]) == matched_message("left", left.room.match_id)
    response = await right_socket.receive_output()
    assert json.loads(response["text"]) == matched_message("right", right.room.match_id)
    assert left.room is right.room
    return (left, left_socket), (right, right_socket)


async def receive_control_message(socket: ApplicationCommunicator) -> dict[str, object]:
    async with asyncio.timeout(3):
        while True:
            response = await socket.receive_output()
            message = json.loads(response["text"])
            if message["type"] != "state":
                return dict(message)


async def receive_state_with_ack(
    socket: ApplicationCommunicator, expected_ack: InputAck
) -> StateMessage:
    async with asyncio.timeout(3):
        while True:
            response = await socket.receive_output()
            message = cast(ServerMessage, json.loads(response["text"]))
            assert message["type"] == "state"
            if message["input_ack"] == expected_ack:
                return message


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_join_validates_settings_before_starting_a_game(player: User) -> None:
    async def run() -> None:
        consumer, communicator = await connect_player(player)
        invalid_settings: tuple[object, ...] = (
            None,
            [],
            {"ball_speed": True},
            {"ball_speed": 11},
            {"paddle_height": 100.5},
            {"power_ups": "true"},
            {"map": "unknown"},
            {"width": 960},
        )

        for mode in ("local", "online"):
            for settings in invalid_settings:
                await send_message(
                    communicator, {"type": "join", "mode": mode, "settings": settings}
                )
                assert await receive_control_message(communicator) == {
                    "type": "error",
                    "code": "invalid_settings",
                }
                assert not consumer.waiting
                assert consumer.room.match_id is None
                assert consumer.room.loop_task is None

        assert len(GameConsumer.matchmaking) == 0
        assert not GameConsumer.active_user_ids
        assert not await Match.objects.aexists()

        await send_message(
            communicator,
            {"type": "join", "mode": "local", "settings": CUSTOM_SETTINGS},
        )
        response = await communicator.receive_output()
        message = json.loads(response["text"])
        assert message["type"] == "state"
        assert message["state"]["settings"] == CUSTOM_GAME_SETTINGS.to_state()

        engine = consumer.room.engine
        assert engine.settings == CUSTOM_GAME_SETTINGS
        assert (engine.width, engine.height) == (960, 480)
        assert engine.left_paddle.height == engine.right_paddle.height == 150
        assert hypot(engine.ball.vx, engine.ball.vy) == pytest.approx(8.0)
        await send_message(communicator, {"type": "join", "mode": "local", "settings": {}})
        await send_message(communicator, {"type": "leave"})
        await receive_end(communicator)
        assert consumer.room.engine is engine
        assert engine.settings == CUSTOM_GAME_SETTINGS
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
@pytest.mark.usefixtures("isolated_matchmaking")
def test_online_settings_match_and_survive_reconnection(player: User, opponent: User) -> None:
    custom_opponent = User.objects.create_user(
        username="custom_opponent", email="custom@example.com", display_name="Custom Opponent"
    )

    async def run() -> None:
        default, default_socket = await connect_player(player)
        left, left_socket = await connect_player(opponent)
        right, right_socket = await connect_player(custom_opponent)

        await send_message(default_socket, {"type": "join", "mode": "online"})
        assert await receive_control_message(default_socket) == {"type": "waiting"}

        join_message: dict[str, object] = {
            "type": "join",
            "mode": "online",
            "settings": CUSTOM_SETTINGS,
        }
        await send_message(left_socket, join_message)
        assert await receive_control_message(left_socket) == {"type": "waiting"}
        assert default.waiting and left.waiting
        assert len(GameConsumer.matchmaking) == 2
        assert not await Match.objects.aexists()

        await send_message(right_socket, join_message)
        assert await receive_control_message(left_socket) == matched_message(
            "left", left.room.match_id
        )
        assert await receive_control_message(right_socket) == matched_message(
            "right", right.room.match_id
        )
        room = left.room
        match_id = room.match_id
        assert match_id is not None
        assert right.room is room
        assert default.waiting
        assert default.room.match_id is None
        assert len(GameConsumer.matchmaking) == 1
        assert room.engine.settings == CUSTOM_GAME_SETTINGS

        for socket in (left_socket, right_socket):
            snapshot = await receive_state_with_ack(socket, {"left": None, "right": None})
            assert snapshot["state"]["settings"] == CUSTOM_GAME_SETTINGS.to_state()

        await disconnect_player(right_socket)
        assert await receive_control_message(left_socket) == {"type": "paused"}
        resumed, resumed_socket = await connect_player(custom_opponent)
        await send_message(resumed_socket, {"type": "resume", "match_id": match_id})
        assert await receive_control_message(resumed_socket) == {
            "type": "resumed",
            "side": "right",
            "input_ack": None,
        }
        assert await receive_control_message(left_socket) == {
            "type": "resumed",
            "side": "left",
            "input_ack": None,
        }
        assert resumed.room is room
        snapshot = await receive_state_with_ack(resumed_socket, {"left": None, "right": None})
        assert snapshot["state"]["settings"] == CUSTOM_GAME_SETTINGS.to_state()

        await send_message(resumed_socket, {"type": "leave"})
        await receive_end(left_socket)
        await disconnect_player(left_socket)
        await disconnect_player(resumed_socket)
        await disconnect_player(default_socket)
        assert not len(GameConsumer.matchmaking)
        assert not GameConsumer.online_rooms
        assert not GameConsumer.active_user_ids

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
@pytest.mark.usefixtures("isolated_matchmaking")
def test_online_match_pauses_and_resumes_for_the_same_account(
    player: User,
    opponent: User,
) -> None:
    intruder = User.objects.create_user(
        username="intruder", email="intruder@example.com", display_name="Intruder"
    )

    async def run() -> None:
        (left, left_socket), (right, right_socket) = await connect_online_match(player, opponent)
        room = left.room
        match_id = room.match_id
        assert match_id is not None
        resume: dict[str, object] = {"type": "resume", "match_id": match_id}
        room.engine.score.add_point("right")
        await send_message(left_socket, {"type": "input", "left": 1, "right": 0, "input_seq": 3})
        await send_message(right_socket, {"type": "input", "left": 0, "right": -1, "input_seq": 7})
        await receive_state_with_ack(right_socket, {"left": 3, "right": 7})

        resumed, resumed_socket = await connect_player(opponent)
        await send_message(resumed_socket, resume)
        assert await receive_control_message(resumed_socket) == {
            "type": "error",
            "code": "resume_pending",
        }
        assert resumed.room is not room
        assert room.connections == {left.channel_name, right.channel_name}
        assert not room.reconnect_deadlines

        # The second socket originally owned the loop's broadcast callback.
        started = asyncio.get_running_loop().time()
        await disconnect_player(right_socket)
        assert await receive_control_message(left_socket) == {"type": "paused"}
        deadline = room.reconnect_deadlines["right"]
        assert started + 15 <= deadline <= asyncio.get_running_loop().time() + 15
        timer = room.reconnect_tasks["right"]
        assert not timer.done()
        assert not room.has_players()
        assert room.loop_task is None
        assert room.connections == {left.channel_name}
        assert right.channel_name not in room.senders
        assert GameConsumer.active_user_ids == {player.pk, opponent.pk}
        frozen_state = room.engine.get_state()
        next_seq = room.next_state_seq

        stranger, stranger_socket = await connect_player(intruder)
        await send_message(stranger_socket, resume)
        assert await receive_control_message(stranger_socket) == {
            "type": "error",
            "code": "resume_unavailable",
        }
        assert stranger.room is not room
        await disconnect_player(stranger_socket)
        match = await Match.objects.aget(pk=match_id)
        assert match.status == Match.Status.IN_PROGRESS
        assert not await PlayerStats.objects.aexists()
        assert room.engine.get_state() == frozen_state
        assert room.next_state_seq == next_seq

        await send_message(resumed_socket, resume)
        assert await receive_control_message(left_socket) == {
            "type": "resumed",
            "side": "left",
            "input_ack": 3,
        }
        assert await receive_control_message(resumed_socket) == {
            "type": "resumed",
            "side": "right",
            "input_ack": 7,
        }
        assert resumed.room is room
        assert room.match_id == match_id
        assert room.connections == {left.channel_name, resumed.channel_name}
        assert set(room.senders) == room.connections
        assert not room.reconnect_deadlines
        assert not room.reconnect_tasks
        completed, _ = await asyncio.wait((timer,), timeout=3)
        assert timer in completed and timer.cancelled()
        assert room.get_inputs() == (0, 0)

        resumed_state = await receive_state_with_ack(resumed_socket, {"left": 3, "right": 7})
        assert resumed_state["state_seq"] >= next_seq
        assert resumed_state["state"]["score"] == frozen_state["score"]
        assert resumed_state["state"]["left_paddle"] == frozen_state["left_paddle"]
        assert resumed_state["state"]["right_paddle"] == frozen_state["right_paddle"]

        await send_message(resumed_socket, {"type": "input", "left": 0, "right": 1, "input_seq": 7})
        await send_message(resumed_socket, {"type": "join", "mode": "online"})
        assert await receive_control_message(resumed_socket) == {
            "type": "error",
            "code": "already_in_match",
        }
        assert room.get_inputs() == (0, 0)

        await send_message(resumed_socket, {"type": "input", "left": 0, "right": 1, "input_seq": 8})
        moving = await receive_state_with_ack(resumed_socket, {"left": 3, "right": 8})
        assert moving["state"]["right_paddle"]["y"] > frozen_state["right_paddle"]["y"]
        assert await Match.objects.acount() == 1

        await send_message(resumed_socket, {"type": "leave"})
        assert (await receive_end(left_socket))["winner"] == "left"
        await disconnect_player(left_socket)
        await disconnect_player(resumed_socket)
        assert not GameConsumer.online_rooms
        assert not GameConsumer.active_user_ids

    asyncio.run(run())


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_online_match_waits_for_both_players_to_reconnect(
    player: User,
    opponent: User,
) -> None:
    async def run() -> None:
        (left, left_socket), (_, right_socket) = await connect_online_match(player, opponent)
        room = left.room
        match_id = room.match_id
        assert match_id is not None
        resume: dict[str, object] = {"type": "resume", "match_id": match_id}

        await disconnect_player(left_socket)
        assert await receive_control_message(right_socket) == {"type": "paused"}
        left_deadline = room.reconnect_deadlines["left"]
        left_timer = room.reconnect_tasks["left"]
        await disconnect_player(right_socket)
        right_timer = room.reconnect_tasks["right"]
        assert not room.connections

        right, right_socket = await connect_player(opponent)
        await send_message(right_socket, resume)
        assert await receive_control_message(right_socket) == {"type": "paused"}
        assert right.room is room
        assert room.connections == {right.channel_name}
        assert room.reconnect_deadlines == {"left": left_deadline}
        assert room.reconnect_tasks == {"left": left_timer}
        assert not left_timer.done()
        assert room.loop_task is None

        left, left_socket = await connect_player(player)
        await send_message(left_socket, resume)
        assert await receive_control_message(left_socket) == {
            "type": "resumed",
            "side": "left",
            "input_ack": None,
        }
        assert await receive_control_message(right_socket) == {
            "type": "resumed",
            "side": "right",
            "input_ack": None,
        }
        assert left.room is right.room is room
        assert room.connections == {left.channel_name, right.channel_name}
        assert not room.reconnect_deadlines
        assert not room.reconnect_tasks
        completed, pending = await asyncio.wait((left_timer, right_timer), timeout=3)
        assert not pending
        assert all(timer.cancelled() for timer in completed)
        await receive_state_with_ack(left_socket, {"left": None, "right": None})

        await send_message(left_socket, {"type": "leave"})
        await receive_end(right_socket)
        await disconnect_player(left_socket)
        await disconnect_player(right_socket)

    asyncio.run(run())


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_online_match_stays_paused_when_peer_resumed_message_fails(
    player: User,
    opponent: User,
) -> None:
    async def run() -> None:
        (left, left_socket), (_, right_socket) = await connect_online_match(player, opponent)
        room = left.room
        match_id = room.match_id
        assert match_id is not None
        resume: dict[str, object] = {"type": "resume", "match_id": match_id}
        await disconnect_player(right_socket)
        assert await receive_control_message(left_socket) == {"type": "paused"}
        next_seq = room.next_state_seq
        frozen_state = room.engine.get_state()
        send_left = room.senders[left.channel_name]

        async def fail_resumed(message: ServerMessage) -> None:
            if message["type"] == "resumed":
                raise OSError("Peer socket closed during resume")
            await send_left(message)

        room.senders[left.channel_name] = fail_resumed
        right, right_socket = await connect_player(opponent)
        await send_message(right_socket, resume)
        assert await receive_control_message(right_socket) == {
            "type": "resumed",
            "side": "right",
            "input_ack": None,
        }
        assert await receive_control_message(right_socket) == {"type": "paused"}
        assert right.room is room
        assert room.connections == {right.channel_name}
        assert set(room.senders) == room.connections
        assert room.loop_task is None
        assert set(room.reconnect_deadlines) == {"left"}
        assert set(room.reconnect_tasks) == {"left"}
        deadline = room.reconnect_deadlines["left"]

        # The transport error must detach the peer before its disconnect arrives.
        await disconnect_player(left_socket)
        assert room.reconnect_deadlines == {"left": deadline}
        assert room.next_state_seq == next_seq
        assert room.engine.get_state() == frozen_state

        left, left_socket = await connect_player(player)
        await send_message(left_socket, resume)
        assert await receive_control_message(left_socket) == {
            "type": "resumed",
            "side": "left",
            "input_ack": None,
        }
        assert await receive_control_message(right_socket) == {
            "type": "resumed",
            "side": "right",
            "input_ack": None,
        }
        assert left.room is right.room is room
        assert not room.reconnect_deadlines
        assert not room.reconnect_tasks
        state = await receive_state_with_ack(right_socket, {"left": None, "right": None})
        assert state["state_seq"] == next_seq

        await send_message(left_socket, {"type": "leave"})
        await receive_end(right_socket)
        await disconnect_player(left_socket)
        await disconnect_player(right_socket)

    asyncio.run(run())


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
@pytest.mark.parametrize("expire", [True, False], ids=["expiry", "leave"])
def test_paused_match_forfeits_once_on_expiry_or_explicit_leave(
    player: User,
    opponent: User,
    monkeypatch: pytest.MonkeyPatch,
    expire: bool,
) -> None:
    winner = player if expire else opponent
    loser = opponent if expire else player
    if expire:
        monkeypatch.setattr("game_server.consumer.RECONNECT_WINDOW_SECONDS", 0.1)

    async def run() -> None:
        (left, left_socket), (_, right_socket) = await connect_online_match(player, opponent)
        room = left.room
        match_id = room.match_id
        assert match_id is not None
        await disconnect_player(right_socket)
        assert await receive_control_message(left_socket) == {"type": "paused"}
        if not expire:
            timer = room.reconnect_tasks["right"]
            await send_message(left_socket, {"type": "leave"})
        end = await receive_end(left_socket)
        assert end["winner"] == ("left" if expire else "right")
        assert end["reason"] == "forfeit"
        if not expire:
            completed, _ = await asyncio.wait((timer,), timeout=3)
            assert timer in completed and timer.cancelled()
        assert room.finished
        assert not room.reconnect_deadlines
        assert not room.reconnect_tasks
        assert not GameConsumer.online_rooms
        assert not GameConsumer.active_user_ids

        _, late_socket = await connect_player(opponent)
        await send_message(late_socket, {"type": "resume", "match_id": match_id})
        assert await receive_control_message(late_socket) == {
            "type": "error",
            "code": "resume_unavailable",
        }
        await disconnect_player(left_socket)
        await disconnect_player(late_socket)

    asyncio.run(run())
    match = Match.objects.get()
    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.FORFEIT
    assert match.players.get(is_winner=True).user == winner
    winner_stats = PlayerStats.objects.get(user=winner)
    loser_stats = PlayerStats.objects.get(user=loser)
    assert (winner_stats.wins, winner_stats.losses) == (1, 0)
    assert (loser_stats.wins, loser_stats.losses) == (0, 1)


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_online_play_with_100_ms_one_way_latency(
    player: User,
    opponent: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        latency = 0.1
        left, left_socket = await connect_player(player)
        right, right_socket = await connect_player(opponent)
        next_seq = 0
        last_ack: InputAck = {"left": None, "right": None}

        async def send_with_latency(
            socket: ApplicationCommunicator, *messages: dict[str, object]
        ) -> None:
            await asyncio.sleep(latency)
            for message in messages:
                await send_message(socket, message)

        async def read_message(socket: ApplicationCommunicator) -> ServerMessage:
            response = await socket.receive_output(timeout=3)
            return cast(ServerMessage, json.loads(response["text"]))

        def verify_state_sequence(message: StateMessage) -> None:
            nonlocal next_seq, last_ack
            assert message["state_seq"] == next_seq
            next_seq += 1
            ack = message["input_ack"]
            for previous, current in (
                (last_ack["left"], ack["left"]),
                (last_ack["right"], ack["right"]),
            ):
                if previous is not None:
                    assert current is not None and current >= previous
            last_ack = ack

        async def read_shared_state(expected_ack: InputAck) -> StateMessage:
            async with asyncio.timeout(3):
                while True:
                    left_message, right_message = await asyncio.gather(
                        read_message(left_socket), read_message(right_socket)
                    )
                    assert left_message == right_message
                    assert left_message["type"] == "state"
                    verify_state_sequence(left_message)
                    if left_message["input_ack"] == expected_ack:
                        return left_message

        async with asyncio.TaskGroup() as deliveries:

            def delay_server_frames(consumer: GameConsumer) -> None:
                send_frame = consumer.base_send

                async def deliver(message: dict[str, object]) -> None:
                    await asyncio.sleep(latency)
                    await send_frame(message)

                async def queue_frame(message: dict[str, object]) -> None:
                    # The simulation keeps ticking while each frame is in transit.
                    deliveries.create_task(deliver(message))

                monkeypatch.setattr(consumer, "base_send", queue_frame)

            delay_server_frames(left)
            delay_server_frames(right)
            join: dict[str, object] = {"type": "join", "mode": "online"}
            await send_with_latency(left_socket, join)
            assert await read_message(left_socket) == {"type": "waiting"}
            await send_with_latency(right_socket, join)
            assert await read_message(left_socket) == matched_message("left", left.room.match_id)
            assert await read_message(right_socket) == matched_message("right", right.room.match_id)

            initial = await read_shared_state({"left": None, "right": None})
            await asyncio.gather(
                send_with_latency(
                    left_socket, {"type": "input", "left": 1, "right": 1, "input_seq": 2}
                ),
                send_with_latency(
                    right_socket, {"type": "input", "left": -1, "right": -1, "input_seq": 0}
                ),
            )
            moving = await read_shared_state({"left": 2, "right": 0})
            assert moving["state"]["left_paddle"]["y"] > initial["state"]["left_paddle"]["y"]
            assert moving["state"]["right_paddle"]["y"] < initial["state"]["right_paddle"]["y"]

            await asyncio.gather(
                send_with_latency(
                    left_socket, {"type": "input", "left": 0, "right": 0, "input_seq": 3}
                ),
                send_with_latency(
                    right_socket, {"type": "input", "left": 0, "right": 0, "input_seq": 1}
                ),
            )
            stopped = await read_shared_state({"left": 3, "right": 1})

            ignored_sequences = [2, 3, False, -1, 3.5, MAX_INPUT_SEQ + 1, "4", None]
            ignored_messages: list[dict[str, object]] = [
                {"type": "input", "left": -1, "right": 0, "input_seq": seq}
                for seq in ignored_sequences
            ]
            ignored_messages.append({"type": "input", "left": -1, "right": 0})
            # The join error arrives after that socket has processed every input above.
            await send_with_latency(left_socket, *ignored_messages, join)
            async with asyncio.timeout(3):
                while True:
                    message = await read_message(left_socket)
                    if message["type"] == "error":
                        assert message["code"] == "already_in_match"
                        break
                    assert message["type"] == "state"
                    verify_state_sequence(message)
                    assert message["input_ack"] == stopped["input_ack"]
                    assert message["state"]["left_paddle"] == stopped["state"]["left_paddle"]

            message = await read_message(left_socket)
            assert message["type"] == "state"
            verify_state_sequence(message)
            assert message["input_ack"] == stopped["input_ack"]
            assert message["state"]["left_paddle"] == stopped["state"]["left_paddle"]

            await send_with_latency(left_socket, {"type": "leave"})
            assert (await receive_end(left_socket))["reason"] == "forfeit"
            assert (await receive_end(right_socket))["reason"] == "forfeit"
            await disconnect_player(left_socket)
            await disconnect_player(right_socket)

    asyncio.run(run())


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_online_duplicate_join_sends_error(player: User) -> None:
    async def run() -> None:
        waiting, waiting_socket = await connect_player(player)
        duplicate, duplicate_socket = await connect_player(player)
        join_message: dict[str, object] = {"type": "join", "mode": "online"}

        await send_message(waiting_socket, join_message)
        response = await waiting_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}

        for socket in (waiting_socket, duplicate_socket):
            await send_message(socket, join_message)
            response = await socket.receive_output()
            assert json.loads(response["text"]) == {"type": "error", "code": "already_queued"}

        assert waiting.waiting
        assert not duplicate.waiting
        assert len(GameConsumer.matchmaking) == 1
        assert GameConsumer.waiting_consumers == {waiting.channel_name: waiting}
        assert not await Match.objects.aexists()

        await disconnect_player(duplicate_socket)
        await disconnect_player(waiting_socket)

    asyncio.run(run())


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
@pytest.mark.parametrize("reason", [Match.EndReason.SCORE, Match.EndReason.FORFEIT])
def test_online_match_blocks_other_tab_until_finished(
    player: User,
    opponent: User,
    reason: Match.EndReason,
) -> None:
    async def run() -> None:
        left, left_socket = await connect_player(player)
        right, right_socket = await connect_player(opponent)
        other_tab, other_tab_socket = await connect_player(player)
        join_message: dict[str, object] = {"type": "join", "mode": "online"}

        await send_message(left_socket, join_message)
        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}

        await send_message(right_socket, join_message)
        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("left", left.room.match_id)
        response = await right_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("right", right.room.match_id)
        assert left.room is right.room
        match_id = left.room.match_id
        assert match_id is not None
        assert GameConsumer.active_user_ids == {player.pk, opponent.pk}

        await send_message(other_tab_socket, join_message)
        response = await other_tab_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "error", "code": "already_in_match"}

        await send_message(left_socket, join_message)
        async with asyncio.timeout(3):
            while True:
                response = await left_socket.receive_output()
                message = json.loads(response["text"])
                if message["type"] != "state":
                    break
        assert message == {"type": "error", "code": "already_in_match"}
        assert not other_tab.waiting
        assert len(GameConsumer.matchmaking) == 0
        assert await Match.objects.acount() == 1

        if reason == Match.EndReason.SCORE:
            while left.room.engine.score.get_winner() is None:
                left.room.engine.score.add_point("left")
        else:
            await send_message(left_socket, {"type": "leave"})

        await receive_end(left_socket)
        await receive_end(right_socket)
        assert not GameConsumer.active_user_ids
        match = await Match.objects.aget(pk=match_id)
        assert match.status == Match.Status.FINISHED
        assert match.end_reason == reason

        await send_message(other_tab_socket, join_message)
        response = await other_tab_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}

        retry, retry_socket = await connect_player(opponent)
        await send_message(retry_socket, join_message)
        response = await other_tab_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("left", other_tab.room.match_id)
        response = await retry_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("right", retry.room.match_id)
        assert other_tab.room is retry.room
        assert other_tab.room.match_id != match_id

        await send_message(retry_socket, {"type": "leave"})
        await receive_end(other_tab_socket)
        await disconnect_player(retry_socket)
        await disconnect_player(other_tab_socket)
        await disconnect_player(right_socket)
        await disconnect_player(left_socket)
        assert not GameConsumer.active_user_ids

    asyncio.run(run())


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
@pytest.mark.parametrize("retry_with_disconnect", [False, True], ids=["leave", "disconnect"])
def test_online_finish_failure_preserves_result_for_retry(
    player: User,
    opponent: User,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    retry_with_disconnect: bool,
) -> None:
    async def run() -> None:
        loop = asyncio.get_running_loop()
        first_save_started = asyncio.Event()
        attempts: list[tuple[str, int | None]] = []

        def finish_after_transient_failure(
            match_id: int,
            score1: int,
            score2: int,
            end_reason: str,
            winner_slot: int | None = None,
        ) -> Match:
            attempts.append((end_reason, winner_slot))
            if len(attempts) == 1:
                loop.call_soon_threadsafe(first_save_started.set)
                raise OperationalError("Temporary match save failure")
            return finish_match(match_id, score1, score2, end_reason, winner_slot)

        monkeypatch.setattr("game_server.consumer.finish_match", finish_after_transient_failure)
        left, left_socket = await connect_player(player)
        right, right_socket = await connect_player(opponent)
        join_message: dict[str, object] = {"type": "join", "mode": "online"}

        await send_message(left_socket, join_message)
        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}
        await send_message(right_socket, join_message)
        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("left", left.room.match_id)
        response = await right_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("right", right.room.match_id)
        room = left.room
        assert room is right.room and room.match_id is not None
        assert GameConsumer.active_user_ids == {player.pk, opponent.pk}

        await send_message(left_socket, {"type": "leave"})
        async with asyncio.timeout(3):
            await first_save_started.wait()
            async with room.finish_lock:
                assert room.pending_result is not None
                assert not room.finished
        assert not left_socket.future.done()
        assert not GameConsumer.active_user_ids
        assert attempts == [(Match.EndReason.FORFEIT, 2)]
        match = await Match.objects.aget(pk=room.match_id)
        assert match.status == Match.Status.IN_PROGRESS
        assert not await PlayerStats.objects.aexists()

        # A later departure by the other player must preserve the first result.
        if retry_with_disconnect:
            await disconnect_player(right_socket)
        else:
            await send_message(right_socket, {"type": "leave"})

        end = await receive_end(left_socket)
        assert end["winner"] == "right"
        assert end["reason"] == "forfeit"
        if not retry_with_disconnect:
            assert await receive_end(right_socket) == end
            await disconnect_player(right_socket)

        await disconnect_player(left_socket)
        assert room.finished
        assert room.loop_task is None
        assert attempts == [(Match.EndReason.FORFEIT, 2)] * 2

    asyncio.run(run())
    assert any(
        entry.exc_info and isinstance(entry.exc_info[1], OperationalError)
        for entry in caplog.records
    )
    match = Match.objects.get()
    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.FORFEIT
    assert match.players.get(is_winner=True).user == opponent
    winner_stats = PlayerStats.objects.get(user=opponent)
    loser_stats = PlayerStats.objects.get(user=player)
    assert (winner_stats.wins, winner_stats.losses) == (1, 0)
    assert (loser_stats.wins, loser_stats.losses) == (0, 1)


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_online_waiting_send_failure_allows_retry(
    player: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        consumer, socket = await connect_player(player)
        send_json = consumer.send_json
        fail_next_send = True

        async def fail_initial_waiting(content: ServerMessage) -> None:
            nonlocal fail_next_send
            if fail_next_send:
                fail_next_send = False
                assert content == {"type": "waiting"}
                raise OSError("Socket closed before the first waiting notification")
            await send_json(content)

        monkeypatch.setattr(consumer, "send_json", fail_initial_waiting)
        join_message: dict[str, object] = {"type": "join", "mode": "online"}
        await send_message(socket, join_message)
        await send_message(socket, join_message)

        response = await socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}
        assert consumer.waiting
        assert len(GameConsumer.matchmaking) == 1
        assert GameConsumer.waiting_consumers == {consumer.channel_name: consumer}

        await disconnect_player(socket)
        assert len(GameConsumer.matchmaking) == 0
        assert not GameConsumer.waiting_consumers
        assert not await Match.objects.aexists()

    asyncio.run(run())


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
@pytest.mark.parametrize("failed_side", ["left", "right"])
def test_online_pairing_requeues_player_after_matched_send_failure(
    player: User,
    opponent: User,
    monkeypatch: pytest.MonkeyPatch,
    failed_side: Player,
) -> None:
    async def run() -> None:
        left, left_socket = await connect_player(player)
        right, right_socket = await connect_player(opponent)

        join_message: dict[str, object] = {
            "type": "join",
            "mode": "online",
            "settings": CUSTOM_SETTINGS,
        }
        await send_message(left_socket, join_message)
        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}

        if failed_side == "left":
            failed, failed_socket, failed_user = left, left_socket, player
            remaining, remaining_socket = right, right_socket
        else:
            failed, failed_socket, failed_user = right, right_socket, opponent
            remaining, remaining_socket = left, left_socket

        async def fail_matched(content: ServerMessage) -> None:
            assert content == matched_message(failed_side, failed.room.match_id)
            await failed_socket.send_input({"type": "websocket.disconnect", "code": 1006})
            raise OSError("Socket closed during matchmaking")

        monkeypatch.setattr(failed, "send_json", fail_matched)
        await send_message(right_socket, join_message)

        early_matched = None
        if failed_side == "right":
            response = await remaining_socket.receive_output()
            early_matched = json.loads(response["text"])

        response = await remaining_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}
        await failed_socket.wait()
        assert not failed_socket.future.cancelled()

        assert not failed.waiting
        assert failed.room.match_id is None
        assert remaining.waiting
        assert remaining.side is None
        assert remaining.room.match_id is None
        assert len(GameConsumer.matchmaking) == 1
        assert GameConsumer.waiting_consumers == {remaining.channel_name: remaining}
        assert not GameConsumer.active_user_ids

        cancelled = await Match.objects.aget()
        if failed_side == "right":
            assert early_matched == matched_message("left", cancelled.id)
        assert cancelled.status == Match.Status.CANCELLED
        assert cancelled.end_reason is None
        assert not await cancelled.players.filter(is_winner=True).aexists()
        assert not await PlayerStats.objects.aexists()

        retry, retry_socket = await connect_player(failed_user)
        await send_message(retry_socket, join_message)

        response = await remaining_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("left", remaining.room.match_id)
        response = await retry_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("right", retry.room.match_id)
        assert remaining.room is retry.room
        assert remaining.room.match_id != cancelled.id
        assert remaining.room.engine.settings == CUSTOM_GAME_SETTINGS
        snapshot = await receive_state_with_ack(retry_socket, {"left": None, "right": None})
        assert snapshot["state"]["settings"] == CUSTOM_GAME_SETTINGS.to_state()

        await send_message(retry_socket, {"type": "leave"})
        await receive_end(remaining_socket)
        await disconnect_player(retry_socket)
        await disconnect_player(remaining_socket)

    asyncio.run(run())


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_online_pairing_clears_queue_when_both_sockets_close(
    player: User,
    opponent: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        left, left_socket = await connect_player(player)
        right, right_socket = await connect_player(opponent)

        join_message: dict[str, object] = {"type": "join", "mode": "online"}
        await send_message(left_socket, join_message)
        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}

        send_left = left.send_json

        async def fail_waiting(content: ServerMessage) -> None:
            if content["type"] == "waiting":
                raise OSError("Socket closed before rejoining the queue")

            await send_left(content)

        async def fail_matched(content: ServerMessage) -> None:
            assert content == matched_message("right", right.room.match_id)
            raise OSError("Socket closed during matchmaking")

        monkeypatch.setattr(left, "send_json", fail_waiting)
        monkeypatch.setattr(right, "send_json", fail_matched)
        await send_message(right_socket, join_message)

        response = await left_socket.receive_output()
        matched = json.loads(response["text"])
        await disconnect_player(right_socket)

        assert not left.waiting
        assert len(GameConsumer.matchmaking) == 0
        assert not GameConsumer.waiting_consumers
        assert not GameConsumer.active_user_ids

        await disconnect_player(left_socket)

        cancelled = await Match.objects.aget()
        assert matched == matched_message("left", cancelled.id)

    asyncio.run(run())

    cancelled = Match.objects.get()
    assert cancelled.status == Match.Status.CANCELLED
    assert cancelled.end_reason is None
    assert not cancelled.players.filter(is_winner=True).exists()
    assert not PlayerStats.objects.exists()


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

        await disconnect_player(left_socket)
        await disconnect_player(right_socket)
        assert left.room.loop_task is None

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
@pytest.mark.usefixtures("isolated_matchmaking")
def test_online_win_save_failure_notifies_both_players_before_retry(
    player: User,
    opponent: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts: list[str] = []

    def finish_after_transient_failure(
        match_id: int,
        score1: int,
        score2: int,
        end_reason: str,
        winner_slot: int | None = None,
    ) -> Match:
        attempts.append(end_reason)
        if len(attempts) == 1:
            raise OperationalError("Temporary match save failure")
        return finish_match(match_id, score1, score2, end_reason, winner_slot)

    async def receive_save_failure(socket: ApplicationCommunicator) -> None:
        async with asyncio.timeout(3):
            while True:
                response = await socket.receive_output()
                message = json.loads(response["text"])
                if message["type"] != "state":
                    assert message == {"type": "error", "code": "match_save_failed"}
                    return

    async def run() -> None:
        monkeypatch.setattr("game_server.consumer.finish_match", finish_after_transient_failure)
        left, left_socket = await connect_player(player)
        right, right_socket = await connect_player(opponent)
        join_message: dict[str, object] = {"type": "join", "mode": "online"}

        await send_message(left_socket, join_message)
        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == {"type": "waiting"}
        await send_message(right_socket, join_message)
        response = await left_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("left", left.room.match_id)
        response = await right_socket.receive_output()
        assert json.loads(response["text"]) == matched_message("right", right.room.match_id)
        room = left.room
        assert room is right.room and room.match_id is not None

        while room.engine.score.get_winner() is None:
            room.engine.score.add_point("left")

        await asyncio.gather(receive_save_failure(left_socket), receive_save_failure(right_socket))
        assert not left_socket.future.done()
        assert not right_socket.future.done()
        assert attempts == [Match.EndReason.SCORE]
        match = await Match.objects.aget(pk=room.match_id)
        assert match.status == Match.Status.IN_PROGRESS
        assert not await PlayerStats.objects.aexists()

        # A leave from the winner must retry the result rather than forfeit the match.
        await send_message(left_socket, {"type": "leave"})
        left_end, right_end = await asyncio.gather(
            receive_end(left_socket), receive_end(right_socket)
        )
        assert left_end == right_end
        assert left_end["winner"] == "left"
        assert left_end["reason"] == "win"

        await disconnect_player(left_socket)
        await disconnect_player(right_socket)
        assert attempts == [Match.EndReason.SCORE] * 2

    asyncio.run(run())
    match = Match.objects.get()
    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.SCORE
    assert match.players.get(is_winner=True).user == player
    winner_stats = PlayerStats.objects.get(user=player)
    loser_stats = PlayerStats.objects.get(user=opponent)
    assert (winner_stats.wins, winner_stats.losses) == (1, 0)
    assert (loser_stats.wins, loser_stats.losses) == (0, 1)


@override_settings(
    CHANNEL_LAYERS={
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        }
    }
)
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
@pytest.mark.parametrize("fail_first_save", [False, True], ids=["saved", "retry"])
def test_online_concurrent_disconnects(
    player: User,
    opponent: User,
    monkeypatch: pytest.MonkeyPatch,
    fail_first_save: bool,
) -> None:
    monkeypatch.setattr("game_server.consumer.RECONNECT_WINDOW_SECONDS", 0.1)
    attempts: list[tuple[int, int, int, str, int | None]] = []

    def finish_after_disconnects(
        match_id: int,
        score1: int,
        score2: int,
        end_reason: str,
        winner_slot: int | None = None,
    ) -> Match:
        attempts.append((match_id, score1, score2, end_reason, winner_slot))
        if fail_first_save and len(attempts) == 1:
            raise OperationalError("Temporary match save failure")
        return finish_match(match_id, score1, score2, end_reason, winner_slot)

    monkeypatch.setattr("game_server.consumer.finish_match", finish_after_disconnects)

    async def run() -> None:
        (left, left_socket), (_, right_socket) = await connect_online_match(player, opponent)
        await asyncio.gather(
            disconnect_player(left_socket),
            disconnect_player(right_socket),
        )

        async with asyncio.timeout(4):
            while not left.room.finished:
                await asyncio.sleep(0.01)
            async with left.room.finish_lock:
                assert not left.room.connections
                assert not left.room.senders
        assert left.room.finished
        assert left.room.loop_task is None
        assert not left.room.reconnect_deadlines
        assert not left.room.reconnect_tasks
        assert len(GameConsumer.matchmaking) == 0
        assert not GameConsumer.waiting_consumers
        assert not GameConsumer.online_rooms
        assert not GameConsumer.active_user_ids

    asyncio.run(run())

    assert Match.objects.count() == 1

    match = Match.objects.get()

    assert match.play_mode == Match.PlayMode.ONLINE
    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.FORFEIT
    winner = match.players.get(is_winner=True)
    loser = match.players.get(is_winner=False)
    expected = (match.id, match.players.get(slot=1).score, match.players.get(slot=2).score)
    assert attempts == [(*expected, Match.EndReason.FORFEIT, winner.slot)] * (
        2 if fail_first_save else 1
    )
    assert winner.user_id is not None and loser.user_id is not None
    winner_stats = PlayerStats.objects.get(user_id=winner.user_id)
    loser_stats = PlayerStats.objects.get(user_id=loser.user_id)
    assert (winner_stats.wins, winner_stats.losses) == (1, 0)
    assert (loser_stats.wins, loser_stats.losses) == (0, 1)


def tournament_semifinal(count: int = 4) -> tuple[list[User], Match]:
    players = [
        User.objects.create_user(username=f"t{i}", email=f"t{i}@example.com", display_name=f"t{i}")
        for i in range(count)
    ]
    tournament = Tournament.objects.create(name="Cup", number_of_players=4)
    for user in players[:4]:
        join_tournament(tournament, user)
    start_tournament(tournament)
    semi = tournament.matches.filter(round_number=1).order_by("id").first()
    assert semi is not None
    return players, semi


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_outsider_cannot_join_tournament_match() -> None:
    players, semi = tournament_semifinal(count=5)

    async def run() -> None:
        _, socket = await connect_player(players[4])
        await send_message(socket, {"type": "join", "mode": "tournament", "match_id": semi.id})
        response = await socket.receive_output()
        message = json.loads(response["text"])
        assert message == {"type": "error", "code": "cannot_join"}
        await disconnect_player(socket)

    asyncio.run(run())
    semi.refresh_from_db()
    assert semi.status == Match.Status.PENDING


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_tournament_waiting_disconnect_frees_the_seat() -> None:
    players, semi = tournament_semifinal()

    async def run() -> None:
        consumer, socket = await connect_player(players[0])
        await send_message(socket, {"type": "join", "mode": "tournament", "match_id": semi.id})
        response = await socket.receive_output()
        message = json.loads(response["text"])
        assert message == {"type": "waiting"}
        assert semi.id in GameConsumer.tournament_waiting
        await disconnect_player(socket)
        assert GameConsumer.tournament_waiting == {}
        assert consumer.waiting is False

    asyncio.run(run())
    semi.refresh_from_db()
    assert semi.status == Match.Status.PENDING


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_tournament_players_meet_on_their_seat_sides() -> None:
    players, semi = tournament_semifinal()

    async def run() -> None:
        left, left_socket = await connect_player(players[0])
        right, right_socket = await connect_player(players[1])
        await send_message(
            right_socket, {"type": "join", "mode": "tournament", "match_id": semi.id}
        )
        right_response = await right_socket.receive_output()
        right_message = json.loads(right_response["text"])
        assert right_message == {"type": "waiting"}
        await send_message(left_socket, {"type": "join", "mode": "tournament", "match_id": semi.id})
        right_matched_response = await right_socket.receive_output()
        right_matched_message = json.loads(right_matched_response["text"])
        left_matched_response = await left_socket.receive_output()
        left_matched_message = json.loads(left_matched_response["text"])
        assert right_matched_message == matched_message("right", semi.id)
        assert left_matched_message == matched_message("left", semi.id)
        assert left.room is right.room
        assert GameConsumer.tournament_waiting == {}
        while left.room.engine.score.get_winner() is None:
            left.room.engine.score.add_point("left")
        end = await receive_end(left_socket)
        assert end["winner"] == "left"
        await disconnect_player(right_socket)
        await disconnect_player(left_socket)

    asyncio.run(run())
    semi.refresh_from_db()
    assert semi.status == Match.Status.FINISHED
    assert semi.next_match is not None
    assert semi.next_match.players.get().user == players[0]


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_tournament_opponent_busy_elsewhere_is_dropped() -> None:
    players, semi = tournament_semifinal()

    async def run() -> None:
        _, right_socket = await connect_player(players[1])
        left, left_socket = await connect_player(players[0])
        await send_message(
            right_socket, {"type": "join", "mode": "tournament", "match_id": semi.id}
        )
        assert json.loads((await right_socket.receive_output())["text"]) == {"type": "waiting"}

        GameConsumer.active_user_ids.add(players[1].id)
        await send_message(left_socket, {"type": "join", "mode": "tournament", "match_id": semi.id})
        right_message = json.loads((await right_socket.receive_output())["text"])
        assert right_message == {"type": "error", "code": "already_in_match"}
        left_message = json.loads((await left_socket.receive_output())["text"])
        assert left_message == {"type": "waiting"}
        assert GameConsumer.tournament_waiting[semi.id] == (left, "left")

        await disconnect_player(right_socket)
        await disconnect_player(left_socket)

    asyncio.run(run())
    semi.refresh_from_db()
    assert semi.status == Match.Status.PENDING


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_tournament_no_show_loses_by_forfeit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("game_server.consumer.TOURNAMENT_NO_SHOW_SECONDS", 0.05)
    players, semi = tournament_semifinal()

    async def run() -> None:
        _, right_socket = await connect_player(players[1])
        await send_message(
            right_socket, {"type": "join", "mode": "tournament", "match_id": semi.id}
        )
        assert json.loads((await right_socket.receive_output())["text"]) == {"type": "waiting"}

        end = await receive_end(right_socket)
        assert end == {
            "type": "end",
            "winner": "right",
            "score": {"left": 0, "right": 0},
            "reason": "forfeit",
        }
        assert GameConsumer.tournament_waiting == {}
        await disconnect_player(right_socket)

    asyncio.run(run())
    semi.refresh_from_db()
    assert semi.status == Match.Status.FINISHED
    assert semi.end_reason == Match.EndReason.FORFEIT
    assert semi.next_match is not None
    assert semi.next_match.players.get().user == players[1]


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_tournament_nobody_waiting_stays_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("game_server.consumer.TOURNAMENT_NO_SHOW_SECONDS", 0.05)
    players, semi = tournament_semifinal()

    async def run() -> None:
        _, right_socket = await connect_player(players[1])
        await send_message(
            right_socket, {"type": "join", "mode": "tournament", "match_id": semi.id}
        )
        assert json.loads((await right_socket.receive_output())["text"]) == {"type": "waiting"}
        await disconnect_player(right_socket)
        await asyncio.sleep(0.2)

    asyncio.run(run())
    semi.refresh_from_db()
    assert semi.status == Match.Status.PENDING


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_failed_no_show_forfeit_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("game_server.consumer.TOURNAMENT_NO_SHOW_SECONDS", 0.05)

    def broken_forfeit(match_id: int, winner_slot: int) -> Match:
        raise OperationalError("database is down")

    monkeypatch.setattr("game_server.consumer.forfeit_no_show", broken_forfeit)
    players, semi = tournament_semifinal()

    async def run() -> None:
        _, right_socket = await connect_player(players[1])
        await send_message(
            right_socket, {"type": "join", "mode": "tournament", "match_id": semi.id}
        )
        assert json.loads((await right_socket.receive_output())["text"])

        async with asyncio.timeout(3):
            message = json.loads((await right_socket.receive_output())["text"])
        assert message == {"type": "error", "code": "match_save_failed"}
        await disconnect_player(right_socket)

    asyncio.run(run())
    semi.refresh_from_db()
    assert semi.status == Match.Status.PENDING


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_tournament_join_on_a_used_socket_is_an_error() -> None:
    players, semi = tournament_semifinal()

    async def run() -> None:
        left, left_socket = await connect_player(players[0])
        _, right_socket = await connect_player(players[1])
        await send_message(left_socket, {"type": "join", "mode": "tournament", "match_id": semi.id})
        assert json.loads((await left_socket.receive_output())["text"]) == {"type": "waiting"}
        await send_message(
            right_socket, {"type": "join", "mode": "tournament", "match_id": semi.id}
        )
        assert json.loads((await left_socket.receive_output())["text"]) == matched_message(
            "left", semi.id
        )
        while left.room.engine.score.get_winner() is None:
            left.room.engine.score.add_point("left")
        await receive_end(left_socket)

        assert semi.next_match_id is not None
        await send_message(
            left_socket, {"type": "join", "mode": "tournament", "match_id": semi.next_match_id}
        )
        message = json.loads((await left_socket.receive_output())["text"])
        assert message == {"type": "error", "code": "socket_used"}

        await disconnect_player(right_socket)
        await disconnect_player(left_socket)

    asyncio.run(run())


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_tournament_start_drops_the_players_online_queue_tabs() -> None:
    players, semi = tournament_semifinal(count=5)

    async def run() -> None:
        _, queued_socket = await connect_player(players[0])
        await send_message(queued_socket, {"type": "join", "mode": "online"})
        assert json.loads((await queued_socket.receive_output())["text"]) == {"type": "waiting"}

        _, left_socket = await connect_player(players[0])
        _, right_socket = await connect_player(players[1])
        await send_message(left_socket, {"type": "join", "mode": "tournament", "match_id": semi.id})
        await left_socket.receive_output()
        await send_message(
            right_socket, {"type": "join", "mode": "tournament", "match_id": semi.id}
        )

        queued_message = json.loads((await queued_socket.receive_output())["text"])
        assert queued_message == {"type": "error", "code": "already_in_match"}
        assert GameConsumer.waiting_consumers == {}
        assert len(GameConsumer.matchmaking) == 0

        _, newcomer_socket = await connect_player(players[4])
        await send_message(newcomer_socket, {"type": "join", "mode": "online"})
        newcomer_message = json.loads((await newcomer_socket.receive_output())["text"])
        assert newcomer_message == {"type": "waiting"}

        for socket in (newcomer_socket, queued_socket, right_socket, left_socket):
            await disconnect_player(socket)

    asyncio.run(run())


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_tournament_join_while_in_the_online_queue_is_an_error() -> None:
    players, semi = tournament_semifinal()

    async def run() -> None:
        _, socket = await connect_player(players[0])
        await send_message(socket, {"type": "join", "mode": "online"})
        assert json.loads((await socket.receive_output())["text"])

        await send_message(socket, {"type": "join", "mode": "tournament", "match_id": semi.id})
        message = json.loads((await socket.receive_output())["text"])
        assert message == {"type": "error", "code": "already_queued"}
        await disconnect_player(socket)

    asyncio.run(run())


@override_settings(CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}})
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("isolated_matchmaking")
def test_tournament_start_db_failure_is_reported_to_both(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken_begin(match_id: int) -> None:
        raise OperationalError("database is down")

    monkeypatch.setattr("game_server.consumer.begin_match", broken_begin)
    players, semi = tournament_semifinal()

    async def run() -> None:
        _, left_socket = await connect_player(players[0])
        _, right_socket = await connect_player(players[1])
        await send_message(left_socket, {"type": "join", "mode": "tournament", "match_id": semi.id})
        assert json.loads((await left_socket.receive_output())["text"]) == {"type": "waiting"}
        await send_message(
            right_socket, {"type": "join", "mode": "tournament", "match_id": semi.id}
        )

        for socket in (left_socket, right_socket):
            message = json.loads((await socket.receive_output())["text"])
            assert message == {"type": "error", "code": "match_save_failed"}
        assert GameConsumer.tournament_waiting == {}

        await disconnect_player(right_socket)
        await disconnect_player(left_socket)

    asyncio.run(run())
    semi.refresh_from_db()
    assert semi.status == Match.Status.PENDING
