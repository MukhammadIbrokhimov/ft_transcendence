import pytest
from django.test import Client

from users.models import Match, PlayerStats, User
from users.ranking import get_player_rank, ranked_player_stats
from users.services import create_match, finish_match


@pytest.fixture
def players(db: None) -> tuple[User, User]:
    """Create two registered users for testing."""
    player1 = User.objects.create_user(
        username="player1",
        email="player1@example.com",
        display_name="Player One",
        password="testpass123",
    )
    player2 = User.objects.create_user(
        username="player2",
        email="player2@example.com",
        display_name="Player Two",
        password="testpass123",
    )
    return player1, player2


@pytest.mark.django_db
def test_online_match_updates_player_stats(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    match = create_match(
        player1,
        player2,
        play_mode=Match.PlayMode.ONLINE,
    )

    finish_match(
        match_id=match.pk,
        score1=11,
        score2=5,
        end_reason=Match.EndReason.SCORE,
    )

    player1_stats = PlayerStats.objects.get(user=player1)
    player2_stats = PlayerStats.objects.get(user=player2)

    assert (player1_stats.wins, player1_stats.losses) == (1, 0)
    assert (player2_stats.wins, player2_stats.losses) == (0, 1)


@pytest.mark.django_db
def test_local_match_does_not_create_player_stats(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    match = create_match(
        player1,
        player2,
        play_mode=Match.PlayMode.LOCAL,
    )

    finish_match(
        match_id=match.pk,
        score1=11,
        score2=5,
        end_reason=Match.EndReason.SCORE,
    )

    assert not PlayerStats.objects.filter(user=player1).exists()
    assert not PlayerStats.objects.filter(user=player2).exists()


@pytest.mark.django_db
def test_local_match_does_not_change_existing_stats(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    PlayerStats.objects.create(user=player1, wins=5, losses=2)
    PlayerStats.objects.create(user=player2, wins=3, losses=4)

    match = create_match(
        player1,
        player2,
        play_mode=Match.PlayMode.LOCAL,
    )

    finish_match(
        match_id=match.pk,
        score1=11,
        score2=5,
        end_reason=Match.EndReason.SCORE,
    )

    stats1 = PlayerStats.objects.get(user=player1)
    stats2 = PlayerStats.objects.get(user=player2)

    assert (stats1.wins, stats1.losses) == (5, 2)
    assert (stats2.wins, stats2.losses) == (3, 4)


@pytest.mark.django_db
def test_forfeit_updates_player_stats(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    match = create_match(
        player1,
        player2,
        play_mode=Match.PlayMode.ONLINE,
    )

    # Player 2 wins despite having the lower score.
    finish_match(
        match_id=match.pk,
        score1=8,
        score2=2,
        end_reason=Match.EndReason.FORFEIT,
        winner_slot=2,
    )

    stats1 = PlayerStats.objects.get(user=player1)
    stats2 = PlayerStats.objects.get(user=player2)

    assert (stats1.wins, stats1.losses) == (0, 1)
    assert (stats2.wins, stats2.losses) == (1, 0)


@pytest.mark.django_db
def test_finishing_match_twice_does_not_double_count(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    match = create_match(
        player1,
        player2,
        play_mode=Match.PlayMode.ONLINE,
    )

    finish_match(
        match_id=match.pk,
        score1=11,
        score2=5,
        end_reason=Match.EndReason.SCORE,
    )

    with pytest.raises(ValueError, match="Match is not in progress"):
        finish_match(
            match_id=match.pk,
            score1=11,
            score2=5,
            end_reason=Match.EndReason.SCORE,
        )

    stats1 = PlayerStats.objects.get(user=player1)
    stats2 = PlayerStats.objects.get(user=player2)

    assert (stats1.wins, stats1.losses) == (1, 0)
    assert (stats2.wins, stats2.losses) == (0, 1)


@pytest.mark.django_db
def test_stats_accumulate_across_multiple_matches(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    # Player 1 wins twice.
    for _ in range(2):
        match = create_match(
            player1,
            player2,
            play_mode=Match.PlayMode.ONLINE,
        )

        finish_match(
            match_id=match.pk,
            score1=11,
            score2=5,
            end_reason=Match.EndReason.SCORE,
        )

    # Player 2 wins once.
    match = create_match(
        player1,
        player2,
        play_mode=Match.PlayMode.ONLINE,
    )

    finish_match(
        match_id=match.pk,
        score1=5,
        score2=11,
        end_reason=Match.EndReason.SCORE,
    )

    stats1 = PlayerStats.objects.get(user=player1)
    stats2 = PlayerStats.objects.get(user=player2)

    assert (stats1.wins, stats1.losses) == (2, 1)
    assert (stats2.wins, stats2.losses) == (1, 2)


@pytest.mark.django_db
def test_failed_match_finish_does_not_update_stats(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    match = create_match(
        player1,
        player2,
        play_mode=Match.PlayMode.ONLINE,
    )

    # A tied score is invalid for a finished match.
    with pytest.raises(ValueError, match="A finished match must have a winner"):
        finish_match(
            match_id=match.pk,
            score1=5,
            score2=5,
            end_reason=Match.EndReason.SCORE,
        )

    match.refresh_from_db()

    assert match.status == Match.Status.IN_PROGRESS
    assert not PlayerStats.objects.filter(user=player1).exists()
    assert not PlayerStats.objects.filter(user=player2).exists()


@pytest.mark.django_db
def test_stats_api_returns_correct_data(
    client: Client,
    players: tuple[User, User],
) -> None:
    player1, player2 = players
    client.force_login(player1)

    match = create_match(player1, player2, Match.PlayMode.ONLINE)
    finish_match(match.pk, 11, 5, Match.EndReason.SCORE)

    response = client.get(f"/api/users/{player1.pk}/stats")

    assert response.status_code == 200

    data = response.json()

    assert data["wins"] == 1
    assert data["losses"] == 0
    assert data["win_rate"] == 100.0
    assert data["rank"] == 1
    assert data["level"] == 1

    assert len(data["achievements"]) == 1
    assert data["achievements"][0]["code"] == "first_win"
    assert data["achievements"][0]["name"] == "First Victory"
    assert data["achievements"][0]["description"] == "Win your first online match."
    assert data["achievements"][0]["unlocked_at"] is not None


@pytest.mark.django_db
def test_stats_api_returns_zero_for_new_player(
    client: Client,
    players: tuple[User, User],
) -> None:
    player1, _ = players
    client.force_login(player1)

    response = client.get(f"/api/users/{player1.pk}/stats")

    assert response.status_code == 200
    assert response.json() == {
        "wins": 0,
        "losses": 0,
        "win_rate": 0.0,
        "rank": None,
        "level": 1,
        "achievements": [],
    }


@pytest.mark.django_db
def test_stats_api_calculates_win_rate(
    client: Client,
    players: tuple[User, User],
) -> None:
    player1, player2 = players
    client.force_login(player1)

    PlayerStats.objects.create(user=player1, wins=2, losses=1)

    response = client.get(f"/api/users/{player1.pk}/stats")

    assert response.status_code == 200
    assert response.json()["win_rate"] == 66.67


@pytest.mark.django_db
def test_stats_api_ranks_players_on_ties(
    client: Client,
    players: tuple[User, User],
) -> None:
    player1, player2 = players
    client.force_login(player1)

    PlayerStats.objects.create(user=player1, wins=5, losses=2)
    PlayerStats.objects.create(user=player2, wins=5, losses=2)

    response1 = client.get(f"/api/users/{player1.pk}/stats")
    response2 = client.get(f"/api/users/{player2.pk}/stats")

    assert response1.status_code == 200
    assert response2.status_code == 200
    assert response1.json()["rank"] == (1 if player1.pk < player2.pk else 2)
    assert response2.json()["rank"] == (1 if player2.pk < player1.pk else 2)


@pytest.mark.django_db
def test_stats_api_returns_404_for_unknown_user(
    client: Client,
    players: tuple[User, User],
) -> None:
    player1, _ = players
    client.force_login(player1)

    response = client.get("/api/users/999999/stats")

    assert response.status_code == 404


@pytest.mark.django_db
def test_stats_api_ignores_local_matches(
    client: Client,
    players: tuple[User, User],
) -> None:
    player1, player2 = players
    client.force_login(player1)

    # Finish a local match.
    match = create_match(
        player1,
        player2,
        play_mode=Match.PlayMode.LOCAL,
    )
    finish_match(match.pk, 11, 5, Match.EndReason.SCORE)

    response = client.get(f"/api/users/{player1.pk}/stats")

    assert response.status_code == 200
    assert response.json() == {
        "wins": 0,
        "losses": 0,
        "win_rate": 0.0,
        "rank": None,
        "level": 1,
        "achievements": [],
    }


@pytest.mark.django_db
def test_stats_api_ranks_by_wins(
    client: Client,
    players: tuple[User, User],
) -> None:
    player1, player2 = players
    client.force_login(player1)

    PlayerStats.objects.create(user=player1, wins=10, losses=5)
    PlayerStats.objects.create(user=player2, wins=8, losses=1)

    response1 = client.get(f"/api/users/{player1.pk}/stats")
    response2 = client.get(f"/api/users/{player2.pk}/stats")

    assert response1.status_code == 200
    assert response2.status_code == 200
    assert response1.json()["rank"] == 1
    assert response2.json()["rank"] == 2


@pytest.mark.django_db
def test_stats_api_ranks_by_fewer_losses(
    client: Client,
    players: tuple[User, User],
) -> None:
    player1, player2 = players
    client.force_login(player1)

    PlayerStats.objects.create(user=player1, wins=5, losses=4)
    PlayerStats.objects.create(user=player2, wins=5, losses=2)

    response1 = client.get(f"/api/users/{player1.pk}/stats")
    response2 = client.get(f"/api/users/{player2.pk}/stats")

    assert response1.status_code == 200
    assert response2.status_code == 200
    assert response1.json()["rank"] == 2
    assert response2.json()["rank"] == 1


@pytest.mark.django_db
def test_stats_api_requires_authentication(
    client: Client,
    players: tuple[User, User],
) -> None:
    player1, _ = players

    response = client.get(f"/api/users/{player1.pk}/stats")

    assert response.status_code == 403


@pytest.mark.django_db
def test_profile_rank_matches_leaderboard_order() -> None:
    players = [
        User.objects.create_user(
            username=f"rank_player_{i}",
            email=f"rank_player_{i}@example.com",
            display_name=f"Rank Player {i}",
            password="TestPassword123!",
        )
        for i in range(5)
    ]

    results = [
        (5, 2),
        (3, 1),
        (3, 1),
        (3, 4),
        (0, 0),
    ]

    for user, (wins, losses) in zip(players, results, strict=True):
        PlayerStats.objects.create(user=user, wins=wins, losses=losses)

    leaderboard = list(ranked_player_stats())

    assert [stats.user_id for stats in leaderboard] == [
        players[0].id,
        players[1].id,
        players[2].id,
        players[3].id,
    ]

    for position, stats in enumerate(leaderboard, start=1):
        assert get_player_rank(stats.user_id, stats.wins, stats.losses) == position

    assert get_player_rank(players[4].id, 0, 0) is None
