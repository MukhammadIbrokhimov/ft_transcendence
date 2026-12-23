import pytest

from game_engine.settings import DEFAULT_SETTINGS, GameSettings, parse_game_settings
from game_server.matchmaking import MatchmakingQueue, WaitingPlayer
from users.models import User


@pytest.fixture
def queue() -> MatchmakingQueue:
    return MatchmakingQueue()


def make_player(number: int, settings: GameSettings = DEFAULT_SETTINGS) -> WaitingPlayer:
    return WaitingPlayer(
        user=User(id=number, username=f"player_{number}"),
        channel_name=f"channel_{number}",
        settings=settings,
    )


def test_first_player_waits(queue: MatchmakingQueue) -> None:
    player = make_player(1)

    assert queue.join(player) == "queued"
    assert len(queue) == 1


def test_players_are_paired_fifo(queue: MatchmakingQueue) -> None:
    players = [make_player(number) for number in range(1, 5)]

    assert queue.join(players[0]) == "queued"
    assert queue.join(players[1]) == ("paired", players[0], players[1])
    assert queue.join(players[2]) == "queued"
    assert queue.join(players[3]) == ("paired", players[2], players[3])
    assert len(queue) == 0


def test_players_wait_for_compatible_settings(queue: MatchmakingQueue) -> None:
    default_player = make_player(1)
    custom_player = make_player(2, parse_game_settings({"ball_speed": 8, "map": "wide"}))
    custom_opponent = make_player(
        3,
        parse_game_settings({"ball_speed": 8.0, "map": "wide", "power_ups": False}),
    )
    default_opponent = make_player(4, parse_game_settings({"ball_speed": 5}))

    assert queue.join(default_player) == "queued"
    assert queue.join(custom_player) == "queued"
    assert len(queue) == 2
    assert queue.join(custom_opponent) == ("paired", custom_player, custom_opponent)
    assert len(queue) == 1
    assert queue.join(default_opponent) == ("paired", default_player, default_opponent)
    assert len(queue) == 0


def test_duplicate_join_is_rejected(queue: MatchmakingQueue) -> None:
    player = make_player(1)

    assert queue.join(player) == "queued"
    assert queue.join(player) == "duplicate"
    assert len(queue) == 1


def test_user_cannot_match_against_self(
    queue: MatchmakingQueue,
) -> None:
    player = make_player(1)
    duplicate = WaitingPlayer(
        user=player.user,
        channel_name="another_channel",
        settings=parse_game_settings({"map": "wide"}),
    )
    changed_settings = WaitingPlayer(
        user=player.user,
        channel_name=player.channel_name,
        settings=parse_game_settings({"ball_speed": 8}),
    )
    opponent = make_player(2)

    assert queue.join(player) == "queued"
    assert queue.join(duplicate) == "duplicate"
    assert queue.join(changed_settings) == "duplicate"
    assert len(queue) == 1
    assert queue.join(opponent) == ("paired", player, opponent)


def test_waiting_player_can_leave(
    queue: MatchmakingQueue,
) -> None:
    player = make_player(1)
    opponent = make_player(2)

    queue.join(player)
    queue.leave(player.channel_name)

    assert len(queue) == 0
    assert queue.join(opponent) == "queued"
    assert len(queue) == 1


def test_unknown_channel_leave_is_ignored(
    queue: MatchmakingQueue,
) -> None:
    player = make_player(1)

    queue.join(player)
    queue.leave("unknown_channel")

    assert len(queue) == 1
