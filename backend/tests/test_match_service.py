import pytest

from users.models import Match, MatchPlayer, User
from users.services import create_match, finish_match


@pytest.fixture
def players(db: None) -> tuple[User, User]:
    player1 = User.objects.create_user(
        username="player1",
        email="player1@example.com",
        display_name="Player One",
        password="test-password-123",
    )
    player2 = User.objects.create_user(
        username="player2",
        email="player2@example.com",
        display_name="Player Two",
        password="test-password-123",
    )
    return player1, player2


@pytest.mark.django_db
def test_create_match(players: tuple[User, User]) -> None:
    player1, player2 = players

    match = create_match(player1, player2)

    assert Match.objects.count() == 1
    assert match.play_mode == Match.PlayMode.ONLINE
    assert match.game_mode == Match.GameMode.MULTIPLAYER
    assert match.status == Match.Status.IN_PROGRESS
    assert match.started_at is not None

    participants = list(MatchPlayer.objects.filter(match=match).order_by("slot"))

    assert len(participants) == 2
    assert participants[0].slot == 1
    assert participants[0].user == player1
    assert participants[1].slot == 2
    assert participants[1].user == player2


@pytest.mark.django_db
def test_finish_match(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2)

    finish_match(match.id, score1=7, score2=3)

    match.refresh_from_db()
    participants = list(MatchPlayer.objects.filter(match=match).order_by("slot"))

    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.SCORE
    assert match.finished_at is not None

    assert participants[0].score == 7
    assert participants[0].is_winner is True
    assert participants[1].score == 3
    assert participants[1].is_winner is False


@pytest.mark.django_db
def test_finish_match_player_two_wins(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2)

    finish_match(match.id, score1=2, score2=7)

    participants = list(MatchPlayer.objects.filter(match=match).order_by("slot"))

    assert participants[0].is_winner is False
    assert participants[1].is_winner is True


@pytest.mark.django_db
def test_cannot_finish_match_twice(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2)

    finish_match(match.id, score1=7, score2=3)

    with pytest.raises(ValueError, match="Match is not in progress"):
        finish_match(match.id, score1=7, score2=3)

    assert MatchPlayer.objects.filter(match=match).count() == 2


@pytest.mark.django_db
def test_cannot_create_match_with_same_user(players: tuple[User, User]) -> None:
    player1, _ = players

    with pytest.raises(ValueError, match="cannot play against themselves"):
        create_match(player1, player1)

    assert Match.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize("score1, score2", [(-1, 3), (7, -1), (5, 5)])
def test_reject_invalid_scores(players: tuple[User, User], score1: int, score2: int) -> None:
    player1, player2 = players
    match = create_match(player1, player2)

    with pytest.raises(ValueError):
        finish_match(match.id, score1=score1, score2=score2)

    match.refresh_from_db()
    assert match.status == Match.Status.IN_PROGRESS
    assert match.finished_at is None

    assert not MatchPlayer.objects.filter(match=match, is_winner=True).exists()
