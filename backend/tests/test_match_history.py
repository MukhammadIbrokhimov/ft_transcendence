import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from users.models import Match, MatchPlayer, User


@pytest.mark.django_db
def test_match_history_is_paginated() -> None:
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

    # Create 12 matches for the same user.
    for _ in range(12):
        match = Match.objects.create(
            play_mode=Match.PlayMode.ONLINE,
            game_mode=Match.GameMode.MULTIPLAYER,
            status=Match.Status.PENDING,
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

    client = APIClient()
    client.force_authenticate(user=user)

    url = reverse("user-match-history", kwargs={"user_id": user.id})

    first_page = client.get(url)
    assert first_page.status_code == 200
    assert first_page.data["count"] == 12
    assert len(first_page.data["results"]) == 10
    assert first_page.data["next"] is not None

    second_page = client.get(url, {"page": 2})
    assert second_page.status_code == 200
    assert len(second_page.data["results"]) == 2
    assert second_page.data["next"] is None
