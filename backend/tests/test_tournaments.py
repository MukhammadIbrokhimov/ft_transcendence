from collections.abc import Callable
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from users.models import Match, Tournament, User
from users.services import create_match, finish_match
from users.tournaments import (
    begin_match,
    first_round,
    join_tournament,
    player_slot,
    round_sizes,
    start_tournament,
)


def make_players(count: int) -> list[User]:
    players: list[User] = []
    for i in range(count):
        players.append(
            User.objects.create_user(
                username=f"player{i}", email=f"player{i}@abc.com", display_name=f"player{i}"
            )
        )
    return players


def make_tournament(players: list[User], size: int) -> Tournament:
    tournament = Tournament.objects.create(
        name="42 Cup",
        number_of_players=size,
    )
    for player in players:
        join_tournament(tournament, player)
    return tournament


def win(match: Match, slot: int) -> None:
    match.status = Match.Status.IN_PROGRESS
    match.started_at = timezone.now()
    match.save()
    score1, score2 = (5, 3) if slot == 1 else (3, 5)
    finish_match(match.id, score1, score2, Match.EndReason.SCORE)


def test_first_round_with_4_players() -> None:
    assert first_round([10, 20, 30, 40]) == [(10, 20), (30, 40)]


def test_first_round_with_8_players() -> None:
    assert first_round([10, 20, 30, 40, 50, 60, 70, 80]) == [(10, 20), (30, 40), (50, 60), (70, 80)]


def test_round_sizes_with_4_players() -> None:
    assert round_sizes(4) == [2, 1]


def test_round_sizes_with_8_players() -> None:
    assert round_sizes(8) == [4, 2, 1]


@pytest.mark.django_db
def test_4_players_tournament() -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    tournament.refresh_from_db()

    assert tournament.matches.count() == 3
    assert tournament.state == Tournament.State.STARTED


@pytest.mark.django_db
def test_8_players_tournament() -> None:
    players = make_players(8)
    tournament = make_tournament(players, 8)
    start_tournament(tournament)
    tournament.refresh_from_db()

    assert tournament.matches.count() == 7
    assert tournament.state == Tournament.State.STARTED


@pytest.mark.django_db
def test_not_full_tournament_is_an_error() -> None:
    players = make_players(3)
    tournament = make_tournament(players, 4)

    with pytest.raises(ValueError, match="Tournament is not full yet"):
        start_tournament(tournament)
    tournament.refresh_from_db()
    assert tournament.state != Tournament.State.STARTED


@pytest.mark.django_db
def test_already_started_is_an_error() -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    tournament.refresh_from_db()
    with pytest.raises(ValueError, match="Tournament cannot be started"):
        start_tournament(tournament)
    assert tournament.state == Tournament.State.STARTED


@pytest.mark.django_db
def test_first_round_order() -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)

    round_1 = tournament.matches.filter(round_number=1).order_by("id")
    first_match = round_1[0]
    second_match = round_1[1]
    seat_1 = first_match.players.get(slot=1)
    seat_2 = first_match.players.get(slot=2)

    assert seat_1.user == players[0]
    assert seat_2.user == players[1]

    seat_1 = second_match.players.get(slot=1)
    seat_2 = second_match.players.get(slot=2)

    assert seat_1.user == players[2]
    assert seat_2.user == players[3]


@pytest.mark.django_db
def test_join_adds_player() -> None:
    player = make_players(1)[0]
    tournament = make_tournament([], 4)
    join_tournament(tournament, player)

    assert tournament.participants.filter(user=player).exists()


@pytest.mark.django_db
def test_join_twice_is_an_error() -> None:
    player = make_players(1)[0]
    tournament = make_tournament([], 4)
    join_tournament(tournament, player)

    with pytest.raises(ValueError, match="You already joined this tournament"):
        join_tournament(tournament, player)


@pytest.mark.django_db
def test_join_full_tournament_is_an_error() -> None:
    players = make_players(5)
    tournament = make_tournament(players[:4], 4)

    with pytest.raises(ValueError, match="Tournament cannot be joined"):
        join_tournament(tournament, players[4])
    assert tournament.participants.count() == 4


@pytest.mark.django_db
def test_join_started_tournament_is_an_error() -> None:
    players = make_players(5)
    tournament = make_tournament(players[:4], 4)
    start_tournament(tournament)

    with pytest.raises(ValueError, match="Tournament cannot be joined"):
        join_tournament(tournament, players[4])


@pytest.mark.django_db
def test_create_tournament(client: Client) -> None:
    player = make_players(1)[0]
    client.force_login(player)
    r = client.post(
        "/api/tournaments",
        {"name": "42 cup", "number_of_players": 4},
        content_type="application/json",
    )
    assert r.status_code == 201
    assert r.json()["state"] == "open_registration"
    assert len(r.json()["players"]) == 1
    assert r.json()["players"][0]["username"] == player.username


@pytest.mark.django_db
def test_create_tournament_of_5_players_is_400(client: Client) -> None:
    player = make_players(1)[0]
    client.force_login(player)
    r = client.post(
        "/api/tournaments",
        {"name": "42 cup", "number_of_players": 5},
        content_type="application/json",
    )

    assert r.status_code == 400
    assert r.json()["number_of_players"] == ["A tournament has 4 or 8 players."]


@pytest.mark.django_db
def test_join_endpoint(client: Client) -> None:
    players = make_players(2)
    tournament = make_tournament(players[:1], 4)
    client.force_login(players[1])
    r = client.post(f"/api/tournaments/{tournament.pk}/join")

    assert r.status_code == 200
    assert len(r.json()["players"]) == 2
    assert r.json()["players"][1]["username"] == players[1].username


@pytest.mark.django_db
def test_join_full_is_400(client: Client) -> None:
    players = make_players(5)
    tournament = make_tournament(players[:4], 4)
    client.force_login(players[4])
    r = client.post(f"/api/tournaments/{tournament.pk}/join")

    assert r.status_code == 400
    assert r.json()["detail"] == "Tournament cannot be joined"
    assert tournament.participants.count() == 4


@pytest.mark.django_db
def test_creator_can_start(client: Client) -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    client.force_login(players[0])

    r = client.post(f"/api/tournaments/{tournament.pk}/start")

    assert r.status_code == 200
    assert r.json()["state"] == "started"


@pytest.mark.django_db
def test_only_creator_can_start(client: Client) -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    client.force_login(players[2])

    r = client.post(f"/api/tournaments/{tournament.pk}/start")

    assert r.status_code == 403
    assert r.json()["detail"] == "Tournament can only be started by its creator"


@pytest.mark.django_db
def test_anonymous_cannot_create(client: Client) -> None:
    r = client.post(
        "/api/tournaments",
        {"name": "42 cup", "number_of_players": 4},
        content_type="application/json",
    )
    assert r.status_code == 403


@pytest.mark.django_db
def test_list_shows_only_open(client: Client) -> None:
    players = make_players(6)
    tournament1 = make_tournament(players[:4], 4)
    tournament2 = make_tournament(players[4:6], 4)

    start_tournament(tournament1)
    tournament1.refresh_from_db()
    client.force_login(players[0])
    r = client.get("/api/tournaments")

    assert len(r.json()) == 1
    assert r.json()[0]["id"] == tournament2.pk


@pytest.mark.django_db
def test_detail(client: Client) -> None:
    players = make_players(2)
    tournament = make_tournament(players[:1], 4)
    client.force_login(players[1])

    r = client.get(f"/api/tournaments/{tournament.pk}")

    assert r.status_code == 200
    assert r.json()["name"] == "42 Cup"
    assert r.json()["matches"] == []


@pytest.mark.django_db
def test_last_join_closes_registration() -> None:
    players = make_players(4)
    tournament = make_tournament(players[:3], 4)

    tournament.refresh_from_db()
    assert tournament.state == Tournament.State.OPEN_REGISTRATION
    join_tournament(tournament, players[3])
    tournament.refresh_from_db()
    assert tournament.state == Tournament.State.CLOSED_REGISTRATION


@pytest.mark.django_db
def test_last_join_response_says_closed(client: Client) -> None:
    players = make_players(4)
    tournament = make_tournament(players[:3], 4)

    client.force_login(players[3])
    r = client.post(f"/api/tournaments/{tournament.id}/join")

    assert r.status_code == 200
    assert r.json()["state"] == Tournament.State.CLOSED_REGISTRATION


@pytest.mark.django_db
def test_semifinal_winners_go_to_final() -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    semifinals = list(tournament.matches.filter(round_number=1).order_by("id"))
    win(semifinals[0], 1)
    win(semifinals[1], 2)
    final = tournament.matches.get(round_number=2)
    assert final.players.get(slot=1).user_id == players[0].id
    assert final.players.get(slot=2).user_id == players[3].id


@pytest.mark.django_db
def test_final_winner_is_champion() -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    semifinals = list(tournament.matches.filter(round_number=1).order_by("id"))
    win(semifinals[0], 2)
    win(semifinals[1], 1)
    final = tournament.matches.get(round_number=2)
    win(final, 2)
    tournament.refresh_from_db()
    assert tournament.winner_user == players[2]
    assert tournament.state == Tournament.State.FINISHED


@pytest.mark.django_db
def test_finalists_are_told_when_final_is_ready(
    monkeypatch: pytest.MonkeyPatch,
    django_capture_on_commit_callbacks: Callable[..., Any],
) -> None:
    sent: list[tuple[int, str, dict[str, Any]]] = []

    def fake_notify(user_id: int, kind: str, data: dict[str, Any]) -> None:
        sent.append((user_id, kind, data))

    monkeypatch.setattr("users.tournaments.notify_user", fake_notify)

    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    sent.clear()
    semifinals = list(tournament.matches.filter(round_number=1).order_by("id"))
    with django_capture_on_commit_callbacks(execute=True):
        win(semifinals[0], 1)
    assert not sent
    with django_capture_on_commit_callbacks(execute=True):
        win(semifinals[1], 2)
    final = tournament.matches.get(round_number=2)
    assert len(sent) == 2
    assert sent == [
        (
            players[0].id,
            "tournament_match_ready",
            {"tournament_id": tournament.id, "match_id": final.id, "round_number": 2},
        ),
        (
            players[3].id,
            "tournament_match_ready",
            {"tournament_id": tournament.id, "match_id": final.id, "round_number": 2},
        ),
    ]


@pytest.mark.django_db
def test_first_round_players_are_told_at_start(
    monkeypatch: pytest.MonkeyPatch, django_capture_on_commit_callbacks: Callable[..., Any]
) -> None:
    sent: list[tuple[int, str, dict[str, Any]]] = []

    def fake_notify(user_id: int, kind: str, data: dict[str, Any]) -> None:
        sent.append((user_id, kind, data))

    monkeypatch.setattr("users.tournaments.notify_user", fake_notify)
    players = make_players(4)
    tournament = make_tournament(players, 4)
    with django_capture_on_commit_callbacks(execute=True):
        start_tournament(tournament)
    assert len(sent) == 4
    notified = [user_id for user_id, kind, data in sent]
    for player in players:
        assert player.id in notified
    for _user_id, kind, data in sent:
        assert kind == "tournament_match_ready"
        assert data["round_number"] == 1


@pytest.mark.django_db
def test_everyone_is_told_who_won(
    monkeypatch: pytest.MonkeyPatch,
    django_capture_on_commit_callbacks: Callable[..., Any],
) -> None:
    sent: list[tuple[int, str, dict[str, Any]]] = []

    def fake_notify(user_id: int, kind: str, data: dict[str, Any]) -> None:
        sent.append((user_id, kind, data))

    monkeypatch.setattr("users.tournaments.notify_user", fake_notify)
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    semifinals = list(tournament.matches.filter(round_number=1).order_by("id"))
    win(semifinals[0], 1)
    win(semifinals[1], 2)
    final = tournament.matches.get(round_number=2)
    sent.clear()
    with django_capture_on_commit_callbacks(execute=True):
        win(final, 2)
    assert len(sent) == 4
    for _user_id, kind, data in sent:
        assert kind == "tournament_finished"
        assert data["winner_id"] == players[3].id


@pytest.mark.django_db
def test_player_slot_rejects_nonexistent_match() -> None:
    player = make_players(1)[0]

    with pytest.raises(ValueError, match="Cannot join this match"):
        player_slot(999_999, player)


@pytest.mark.django_db
def test_player_slot_rejects_non_tournament_match() -> None:
    players = make_players(2)
    match = create_match(players[0], players[1], play_mode=Match.PlayMode.ONLINE)
    match.status = Match.Status.PENDING
    match.save()
    with pytest.raises(ValueError, match="Cannot join this match"):
        player_slot(match.id, players[0])
    with pytest.raises(ValueError, match="Cannot join this match"):
        player_slot(match.id, players[1])


@pytest.mark.django_db
def test_player_slot_rejects_match_not_pending() -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    semifinals = list(tournament.matches.filter(round_number=1).order_by("id"))
    win(semifinals[0], 1)
    with pytest.raises(ValueError, match="Cannot join this match"):
        player_slot(semifinals[0].id, players[0])


@pytest.mark.django_db
def test_player_slot_rejects_match_without_2_players() -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    semifinals = list(tournament.matches.filter(round_number=1).order_by("id"))
    win(semifinals[0], 1)
    final = tournament.matches.get(round_number=2)
    with pytest.raises(ValueError, match="Cannot join this match"):
        player_slot(final.id, players[0])


@pytest.mark.django_db
def test_player_slot_rejects_player_not_from_match() -> None:
    players = make_players(5)
    tournament = make_tournament(players[:4], 4)
    start_tournament(tournament)
    semifinals = list(tournament.matches.filter(round_number=1).order_by("id"))
    with pytest.raises(ValueError, match="Cannot join this match"):
        player_slot(semifinals[0].id, players[4])


@pytest.mark.django_db
def test_player_slot_returns_the_seat() -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    semifinals = list(tournament.matches.filter(round_number=1).order_by("id"))
    assert player_slot(semifinals[0].id, players[0]) == 1
    assert player_slot(semifinals[0].id, players[1]) == 2
    assert player_slot(semifinals[1].id, players[2]) == 1
    assert player_slot(semifinals[1].id, players[3]) == 2
    win(semifinals[0], 2)
    win(semifinals[1], 2)
    final = tournament.matches.get(round_number=2)
    assert player_slot(final.id, players[1]) == 1
    assert player_slot(final.id, players[3]) == 2


@pytest.mark.django_db
def test_begin_match_starts_the_match() -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    semifinals = list(tournament.matches.filter(round_number=1).order_by("id"))
    begin_match(semifinals[0].id)
    semifinals[0].refresh_from_db()
    assert semifinals[0].status == Match.Status.IN_PROGRESS
    assert semifinals[0].started_at is not None


@pytest.mark.django_db
def test_begin_match_rejects_match_not_pending() -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)
    semifinals = list(tournament.matches.filter(round_number=1).order_by("id"))
    begin_match(semifinals[0].id)
    with pytest.raises(ValueError, match="Match cannot be started"):
        begin_match(semifinals[0].id)


@pytest.mark.django_db
def test_detail_shows_the_bracket(client: Client) -> None:
    players = make_players(4)
    tournament = make_tournament(players, 4)
    start_tournament(tournament)

    client.force_login(players[0])
    r = client.get(f"/api/tournaments/{tournament.id}")
    matches = r.json()["matches"]
    assert len(matches) == 3
    assert matches[0]["round_number"] == 1
    assert matches[1]["round_number"] == 1
    assert matches[0]["next_match"] == matches[2]["id"]
    assert matches[1]["next_match"] == matches[2]["id"]
    first_user_ids = [seat["user"] for seat in matches[0]["players"]]
    second_user_ids = [seat["user"] for seat in matches[1]["players"]]
    assert first_user_ids == [players[0].id, players[1].id]
    assert second_user_ids == [players[2].id, players[3].id]
    assert matches[2]["next_match"] is None
    assert matches[2]["players"] == []
    assert matches[2]["round_number"] == 2
