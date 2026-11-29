import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from users.models import Match, MatchPlayer, User


@pytest.fixture
def players(db: None) -> tuple[User, User]:
    user = User.objects.create_user(
        username="player1",
        email="player1@example.com",
        display_name="Player One",
        password="test-password-123",
    )
    opponent = User.objects.create_user(
        username="player2",
        email="player2@example.com",
        display_name="Player Two",
        password="test-password-123",
    )
    return user, opponent


def authenticated_client(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_match_history_is_paginated(players: tuple[User, User]) -> None:
    user, opponent = players

    # Create 12 finished matches for the same user.
    for _ in range(12):
        match = Match.objects.create(
            play_mode=Match.PlayMode.ONLINE,
            game_mode=Match.GameMode.MULTIPLAYER,
            status=Match.Status.FINISHED,
            end_reason=Match.EndReason.SCORE,
            started_at=timezone.now(),
            finished_at=timezone.now(),
        )

        MatchPlayer.objects.create(
            match=match,
            user=user,
            slot=1,
            player_type=MatchPlayer.PlayerType.USER,
            score=7,
            is_winner=True,
        )
        MatchPlayer.objects.create(
            match=match,
            user=opponent,
            slot=2,
            player_type=MatchPlayer.PlayerType.USER,
            score=3,
            is_winner=False,
        )

    client = authenticated_client(user)
    url = reverse("user-match-history", kwargs={"user_id": user.id})

    first_page = client.get(url)

    assert first_page.status_code == 200
    assert first_page.data["count"] == 12
    assert len(first_page.data["results"]) == 10
    assert first_page.data["next"] is not None
    assert first_page.data["previous"] is None

    second_page = client.get(url, {"page": 2})

    assert second_page.status_code == 200
    assert len(second_page.data["results"]) == 2
    assert second_page.data["next"] is None
    assert second_page.data["previous"] is not None


@pytest.mark.django_db
def test_match_history_includes_ai_and_guest_matches(
    players: tuple[User, User],
) -> None:
    user, _ = players

    # Local single-player match against AI.
    ai_match = Match.objects.create(
        play_mode=Match.PlayMode.LOCAL,
        game_mode=Match.GameMode.SINGLE_PLAYER,
        status=Match.Status.FINISHED,
        end_reason=Match.EndReason.SCORE,
        started_at=timezone.now(),
        finished_at=timezone.now(),
    )

    MatchPlayer.objects.create(
        match=ai_match,
        user=user,
        slot=1,
        player_type=MatchPlayer.PlayerType.USER,
        score=7,
        is_winner=True,
    )
    MatchPlayer.objects.create(
        match=ai_match,
        slot=2,
        player_type=MatchPlayer.PlayerType.AI,
        score=3,
        is_winner=False,
    )

    # Local multiplayer match against a guest.
    guest_match = Match.objects.create(
        play_mode=Match.PlayMode.LOCAL,
        game_mode=Match.GameMode.MULTIPLAYER,
        status=Match.Status.FINISHED,
        end_reason=Match.EndReason.SCORE,
        started_at=timezone.now(),
        finished_at=timezone.now(),
    )

    MatchPlayer.objects.create(
        match=guest_match,
        user=user,
        slot=1,
        player_type=MatchPlayer.PlayerType.USER,
        score=7,
        is_winner=True,
    )
    MatchPlayer.objects.create(
        match=guest_match,
        slot=2,
        player_type=MatchPlayer.PlayerType.GUEST,
        guest_name="Guest Sara",
        score=3,
        is_winner=False,
    )

    client = authenticated_client(user)
    url = reverse("user-match-history", kwargs={"user_id": user.id})

    response = client.get(url)

    assert response.status_code == 200
    assert response.data["count"] == 2

    results = {item["id"]: item for item in response.data["results"]}

    assert ai_match.id in results
    assert guest_match.id in results

    ai_players = results[ai_match.id]["players"]
    assert ai_players[0]["display_name"] == "Player One"
    assert ai_players[1]["display_name"] == "AI"

    guest_players = results[guest_match.id]["players"]
    assert guest_players[0]["display_name"] == "Player One"
    assert guest_players[1]["display_name"] == "Guest Sara"


@pytest.mark.django_db
def test_match_history_returns_display_names(
    players: tuple[User, User],
) -> None:
    user, opponent = players

    match = Match.objects.create(
        play_mode=Match.PlayMode.ONLINE,
        game_mode=Match.GameMode.MULTIPLAYER,
        status=Match.Status.FINISHED,
        end_reason=Match.EndReason.SCORE,
        started_at=timezone.now(),
        finished_at=timezone.now(),
    )

    MatchPlayer.objects.create(
        match=match,
        user=user,
        slot=1,
        player_type=MatchPlayer.PlayerType.USER,
        score=7,
        is_winner=True,
    )
    MatchPlayer.objects.create(
        match=match,
        user=opponent,
        slot=2,
        player_type=MatchPlayer.PlayerType.USER,
        score=3,
        is_winner=False,
    )

    client = authenticated_client(user)
    url = reverse("user-match-history", kwargs={"user_id": user.id})

    response = client.get(url)

    assert response.status_code == 200

    participants = response.data["results"][0]["players"]

    assert participants[0]["user"] == user.id
    assert participants[0]["display_name"] == "Player One"
    assert participants[1]["user"] == opponent.id
    assert participants[1]["display_name"] == "Player Two"


@pytest.mark.django_db
def test_match_history_only_returns_user_matches(
    players: tuple[User, User],
) -> None:
    user, opponent = players

    # Match involving the requested user.
    user_match = Match.objects.create(
        play_mode=Match.PlayMode.LOCAL,
        game_mode=Match.GameMode.MULTIPLAYER,
        status=Match.Status.FINISHED,
        end_reason=Match.EndReason.SCORE,
        started_at=timezone.now(),
        finished_at=timezone.now(),
    )

    MatchPlayer.objects.create(
        match=user_match,
        user=user,
        slot=1,
        player_type=MatchPlayer.PlayerType.USER,
        score=7,
        is_winner=True,
    )
    MatchPlayer.objects.create(
        match=user_match,
        user=opponent,
        slot=2,
        player_type=MatchPlayer.PlayerType.USER,
        score=3,
        is_winner=False,
    )

    # Match involving only the opponent and a guest.
    other_match = Match.objects.create(
        play_mode=Match.PlayMode.LOCAL,
        game_mode=Match.GameMode.MULTIPLAYER,
        status=Match.Status.FINISHED,
        end_reason=Match.EndReason.SCORE,
        started_at=timezone.now(),
        finished_at=timezone.now(),
    )

    MatchPlayer.objects.create(
        match=other_match,
        user=opponent,
        slot=1,
        player_type=MatchPlayer.PlayerType.USER,
        score=7,
        is_winner=True,
    )
    MatchPlayer.objects.create(
        match=other_match,
        slot=2,
        player_type=MatchPlayer.PlayerType.GUEST,
        guest_name="Guest Sara",
        score=3,
        is_winner=False,
    )

    client = authenticated_client(user)
    url = reverse("user-match-history", kwargs={"user_id": user.id})

    response = client.get(url)

    assert response.status_code == 200
    assert response.data["count"] == 1
    assert response.data["results"][0]["id"] == user_match.id


@pytest.mark.django_db
def test_match_history_returns_404_for_unknown_user(
    players: tuple[User, User],
) -> None:
    user, _ = players

    client = authenticated_client(user)
    url = reverse("user-match-history", kwargs={"user_id": 999999})

    response = client.get(url)

    assert response.status_code == 404


@pytest.mark.django_db
def test_match_history_orders_players_by_slot(
    players: tuple[User, User],
) -> None:
    user, opponent = players

    match = Match.objects.create(
        play_mode=Match.PlayMode.ONLINE,
        game_mode=Match.GameMode.MULTIPLAYER,
        status=Match.Status.FINISHED,
        end_reason=Match.EndReason.SCORE,
        started_at=timezone.now(),
        finished_at=timezone.now(),
    )

    # Insert slot 2 first to verify ordering is independent of insertion order.
    MatchPlayer.objects.create(
        match=match,
        user=opponent,
        slot=2,
        player_type=MatchPlayer.PlayerType.USER,
        score=3,
        is_winner=False,
    )
    MatchPlayer.objects.create(
        match=match,
        user=user,
        slot=1,
        player_type=MatchPlayer.PlayerType.USER,
        score=7,
        is_winner=True,
    )

    client = authenticated_client(user)
    url = reverse("user-match-history", kwargs={"user_id": user.id})

    response = client.get(url)

    assert response.status_code == 200

    participants = response.data["results"][0]["players"]

    assert [p["slot"] for p in participants] == [1, 2]
    assert [p["display_name"] for p in participants] == [
        "Player One",
        "Player Two",
    ]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "match_status",
    [
        Match.Status.PENDING,
        Match.Status.IN_PROGRESS,
        Match.Status.CANCELLED,
    ],
)
def test_match_history_excludes_unfinished_matches(
    players: tuple[User, User],
    match_status: str,
) -> None:
    user, opponent = players

    match = Match.objects.create(
        play_mode=Match.PlayMode.ONLINE,
        game_mode=Match.GameMode.MULTIPLAYER,
        status=match_status,
        started_at=timezone.now() if match_status == Match.Status.IN_PROGRESS else None,
    )

    MatchPlayer.objects.create(
        match=match,
        user=user,
        slot=1,
        player_type=MatchPlayer.PlayerType.USER,
    )
    MatchPlayer.objects.create(
        match=match,
        user=opponent,
        slot=2,
        player_type=MatchPlayer.PlayerType.USER,
    )

    client = authenticated_client(user)
    url = reverse("user-match-history", kwargs={"user_id": user.id})

    response = client.get(url)

    assert response.status_code == 200
    assert response.data["count"] == 0
    assert response.data["results"] == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    "end_reason",
    [Match.EndReason.SCORE, Match.EndReason.FORFEIT],
)
def test_match_history_includes_finished_matches_by_end_reason(
    players: tuple[User, User],
    end_reason: str,
) -> None:
    user, opponent = players

    match = Match.objects.create(
        play_mode=Match.PlayMode.ONLINE,
        game_mode=Match.GameMode.MULTIPLAYER,
        status=Match.Status.FINISHED,
        end_reason=end_reason,
        started_at=timezone.now(),
        finished_at=timezone.now(),
    )

    MatchPlayer.objects.create(
        match=match,
        user=user,
        slot=1,
        player_type=MatchPlayer.PlayerType.USER,
        score=3 if end_reason == Match.EndReason.FORFEIT else 7,
        is_winner=True,
    )
    MatchPlayer.objects.create(
        match=match,
        user=opponent,
        slot=2,
        player_type=MatchPlayer.PlayerType.USER,
        score=6 if end_reason == Match.EndReason.FORFEIT else 3,
        is_winner=False,
    )

    client = authenticated_client(user)
    url = reverse("user-match-history", kwargs={"user_id": user.id})

    response = client.get(url)

    assert response.status_code == 200
    assert response.data["count"] == 1
    assert response.data["results"][0]["end_reason"] == end_reason
    assert response.data["results"][0]["status"] == Match.Status.FINISHED
