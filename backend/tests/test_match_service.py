import pytest

from users.models import Match, MatchPlayer, PlayerStats, User
from users.services import MatchParticipant, cancel_match, create_match, finish_match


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


# ==================== Match Creation ====================


@pytest.mark.django_db
def test_create_match(players: tuple[User, User]) -> None:
    player1, player2 = players

    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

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
def test_create_match_user_vs_ai(players: tuple[User, User]) -> None:
    player1, _ = players

    match = create_match(
        player1,
        MatchParticipant(player_type=MatchPlayer.PlayerType.AI),
        play_mode=Match.PlayMode.LOCAL,
    )

    participants = list(match.players.order_by("slot"))

    assert match.game_mode == Match.GameMode.SINGLE_PLAYER
    assert participants[0].user == player1
    assert participants[1].player_type == MatchPlayer.PlayerType.AI
    assert participants[1].user is None


@pytest.mark.django_db
def test_create_match_guest_vs_guest() -> None:
    match = create_match(
        MatchParticipant(
            player_type=MatchPlayer.PlayerType.GUEST,
            guest_name="Sara",
        ),
        MatchParticipant(
            player_type=MatchPlayer.PlayerType.GUEST,
            guest_name="Omar",
        ),
        play_mode=Match.PlayMode.LOCAL,
    )

    participants = list(match.players.order_by("slot"))

    assert match.play_mode == Match.PlayMode.LOCAL
    assert match.game_mode == Match.GameMode.MULTIPLAYER
    assert participants[0].guest_name == "Sara"
    assert participants[1].guest_name == "Omar"
    assert all(p.user is None for p in participants)


@pytest.mark.django_db
def test_create_match_guest_vs_ai() -> None:
    match = create_match(
        MatchParticipant(
            player_type=MatchPlayer.PlayerType.GUEST,
            guest_name="Sara",
        ),
        MatchParticipant(player_type=MatchPlayer.PlayerType.AI),
        play_mode=Match.PlayMode.LOCAL,
    )

    participants = list(match.players.order_by("slot"))

    assert match.game_mode == Match.GameMode.SINGLE_PLAYER
    assert participants[0].player_type == MatchPlayer.PlayerType.GUEST
    assert participants[1].player_type == MatchPlayer.PlayerType.AI


@pytest.mark.django_db
def test_create_match_user_vs_guest(players: tuple[User, User]) -> None:
    player1, _ = players

    match = create_match(
        player1,
        MatchParticipant(
            player_type=MatchPlayer.PlayerType.GUEST,
            guest_name="Sara",
        ),
        play_mode=Match.PlayMode.LOCAL,
    )

    participants = list(match.players.order_by("slot"))

    assert match.game_mode == Match.GameMode.MULTIPLAYER
    assert participants[0].user == player1
    assert participants[1].guest_name == "Sara"


# ==================== Match Creation Validation ====================


@pytest.mark.django_db
def test_cannot_create_match_with_same_user(players: tuple[User, User]) -> None:
    player1, _ = players

    with pytest.raises(ValueError, match="cannot play against themselves"):
        create_match(player1, player1, play_mode=Match.PlayMode.ONLINE)

    assert Match.objects.count() == 0


@pytest.mark.django_db
def test_cannot_create_ai_vs_ai_match() -> None:
    ai = MatchParticipant(player_type=MatchPlayer.PlayerType.AI)

    with pytest.raises(ValueError, match="Two AI opponents are not supported"):
        create_match(ai, ai, play_mode=Match.PlayMode.LOCAL)

    assert Match.objects.count() == 0


@pytest.mark.django_db
def test_reject_online_match_with_guest(players: tuple[User, User]) -> None:
    player1, _ = players

    with pytest.raises(ValueError, match="Online matches require two registered users"):
        create_match(
            player1,
            MatchParticipant(
                player_type=MatchPlayer.PlayerType.GUEST,
                guest_name="Sara",
            ),
            play_mode=Match.PlayMode.ONLINE,
        )

    assert Match.objects.count() == 0


@pytest.mark.django_db
def test_reject_online_match_with_ai(players: tuple[User, User]) -> None:
    player1, _ = players

    with pytest.raises(ValueError, match="AI matches must be local"):
        create_match(
            player1,
            MatchParticipant(player_type=MatchPlayer.PlayerType.AI),
            play_mode=Match.PlayMode.ONLINE,
        )

    assert Match.objects.count() == 0


@pytest.mark.django_db
def test_reject_inactive_user(players: tuple[User, User]) -> None:
    player1, player2 = players
    player1.is_active = False
    player1.save(update_fields=["is_active"])

    with pytest.raises(ValueError, match="Inactive users cannot participate"):
        create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    assert Match.objects.count() == 0


@pytest.mark.django_db
def test_reject_guest_without_name() -> None:
    with pytest.raises(ValueError, match="Guest must have a name"):
        create_match(
            MatchParticipant(player_type=MatchPlayer.PlayerType.GUEST),
            MatchParticipant(player_type=MatchPlayer.PlayerType.AI),
            play_mode=Match.PlayMode.LOCAL,
        )

    assert Match.objects.count() == 0


@pytest.mark.django_db
def test_reject_invalid_play_mode(players: tuple[User, User]) -> None:
    player1, player2 = players

    with pytest.raises(ValueError, match="Invalid play mode"):
        create_match(player1, player2, play_mode="invalid")

    assert Match.objects.count() == 0


# ==================== Match Completion ====================


@pytest.mark.django_db
def test_finish_match(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    finish_match(
        match.id,
        score1=7,
        score2=3,
        end_reason=Match.EndReason.SCORE,
    )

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
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    finish_match(
        match.id,
        score1=2,
        score2=7,
        end_reason=Match.EndReason.SCORE,
    )

    participants = list(MatchPlayer.objects.filter(match=match).order_by("slot"))

    assert participants[0].is_winner is False
    assert participants[1].is_winner is True


@pytest.mark.django_db
def test_finish_match_by_forfeit(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    finish_match(
        match.id,
        score1=3,
        score2=6,
        end_reason=Match.EndReason.FORFEIT,
        winner_slot=1,
    )

    match.refresh_from_db()
    participants = list(match.players.order_by("slot"))

    assert match.status == Match.Status.FINISHED
    assert match.end_reason == Match.EndReason.FORFEIT
    assert participants[0].score == 3
    assert participants[0].is_winner is True
    assert participants[1].score == 6
    assert participants[1].is_winner is False


@pytest.mark.django_db
def test_finish_match_vs_ai(players: tuple[User, User]) -> None:
    player1, _ = players

    match = create_match(
        player1,
        MatchParticipant(player_type=MatchPlayer.PlayerType.AI),
        play_mode=Match.PlayMode.LOCAL,
    )

    finish_match(
        match.id,
        score1=7,
        score2=3,
        end_reason=Match.EndReason.SCORE,
    )

    participants = list(match.players.order_by("slot"))

    assert participants[0].is_winner is True
    assert participants[1].is_winner is False
    assert participants[1].score == 3


# ==================== Match Completion Validation ====================


@pytest.mark.django_db
def test_cannot_finish_match_twice(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    finish_match(
        match.id,
        score1=7,
        score2=3,
        end_reason=Match.EndReason.SCORE,
    )

    with pytest.raises(ValueError, match="Match is not in progress"):
        finish_match(
            match.id,
            score1=7,
            score2=3,
            end_reason=Match.EndReason.SCORE,
        )

    assert MatchPlayer.objects.filter(match=match).count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize("score1, score2", [(-1, 3), (7, -1), (5, 5)])
def test_reject_invalid_scores(
    players: tuple[User, User],
    score1: int,
    score2: int,
) -> None:
    player1, player2 = players
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    with pytest.raises(ValueError):
        finish_match(
            match.id,
            score1=score1,
            score2=score2,
            end_reason=Match.EndReason.SCORE,
        )

    match.refresh_from_db()
    assert match.status == Match.Status.IN_PROGRESS
    assert match.finished_at is None
    assert not MatchPlayer.objects.filter(match=match, is_winner=True).exists()


@pytest.mark.django_db
def test_forfeit_requires_winner(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    with pytest.raises(ValueError, match="Forfeit requires a valid winner slot"):
        finish_match(
            match.id,
            score1=3,
            score2=6,
            end_reason=Match.EndReason.FORFEIT,
        )

    match.refresh_from_db()
    assert match.status == Match.Status.IN_PROGRESS


@pytest.mark.django_db
def test_reject_invalid_end_reason(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    with pytest.raises(ValueError, match="Invalid end reason"):
        finish_match(
            match.id,
            score1=7,
            score2=3,
            end_reason="invalid",
        )

    match.refresh_from_db()
    assert match.status == Match.Status.IN_PROGRESS


@pytest.mark.django_db
def test_reject_winner_slot_for_normal_match(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    with pytest.raises(ValueError, match="Winner is determined by score"):
        finish_match(
            match.id,
            score1=7,
            score2=3,
            end_reason=Match.EndReason.SCORE,
            winner_slot=2,
        )

    match.refresh_from_db()
    assert match.status == Match.Status.IN_PROGRESS


# ==================== Match Cancellation ====================


@pytest.mark.django_db
def test_cancel_match(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    stats1, _ = PlayerStats.objects.get_or_create(user=player1)
    stats2, _ = PlayerStats.objects.get_or_create(user=player2)

    original_stats = (
        stats1.wins,
        stats1.losses,
        stats2.wins,
        stats2.losses,
    )

    cancelled = cancel_match(match.id)

    match.refresh_from_db()
    stats1.refresh_from_db()
    stats2.refresh_from_db()

    assert cancelled.id == match.id
    assert match.status == Match.Status.CANCELLED
    assert match.finished_at is not None
    assert match.end_reason is None

    assert not match.players.filter(is_winner=True).exists()

    assert (
        stats1.wins,
        stats1.losses,
        stats2.wins,
        stats2.losses,
    ) == original_stats


@pytest.mark.django_db
def test_cannot_cancel_match_twice(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    cancel_match(match.id)

    with pytest.raises(ValueError, match="Match is not in progress"):
        cancel_match(match.id)


@pytest.mark.django_db
def test_cannot_finish_cancelled_match(players: tuple[User, User]) -> None:
    player1, player2 = players
    match = create_match(player1, player2, play_mode=Match.PlayMode.ONLINE)

    cancel_match(match.id)

    with pytest.raises(ValueError, match="Match is not in progress"):
        finish_match(
            match.id,
            score1=0,
            score2=0,
            end_reason=Match.EndReason.FORFEIT,
            winner_slot=2,
        )

    match.refresh_from_db()

    assert match.status == Match.Status.CANCELLED
    assert match.end_reason is None
    assert not match.players.filter(is_winner=True).exists()
