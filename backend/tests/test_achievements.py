import pytest

from users.achievements import calculate_level, unlock_achievement
from users.models import Achievement, Match, MatchPlayer, PlayerStats, User, UserAchievement
from users.services import MatchParticipant, cancel_match, create_match, finish_match


@pytest.fixture
def players(db: None) -> tuple[User, User]:
    """Create two registered players."""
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


def play_online_match(player1: User, player2: User, player1_wins: bool = True) -> None:
    """Create and finish one online match."""
    match = create_match(player1, player2, Match.PlayMode.ONLINE)

    finish_match(
        match_id=match.pk,
        score1=11 if player1_wins else 5,
        score2=5 if player1_wins else 11,
        end_reason=Match.EndReason.SCORE,
    )


def play_ai_match(player: User, player_wins: bool = True) -> None:
    """Create and finish one match against AI."""
    ai = MatchParticipant(player_type=MatchPlayer.PlayerType.AI)
    match = create_match(player, ai, Match.PlayMode.LOCAL)

    finish_match(
        match_id=match.pk,
        score1=11 if player_wins else 5,
        score2=5 if player_wins else 11,
        end_reason=Match.EndReason.SCORE,
    )


def achievement_codes(user: User) -> set[str]:
    """Return the codes of achievements unlocked by a player."""
    return set(
        UserAchievement.objects.filter(user=user).values_list(
            "achievement__code",
            flat=True,
        )
    )


# ==================== Levels ====================


@pytest.mark.parametrize(
    ("wins", "expected_level"),
    [
        (0, 1),
        (1, 1),
        (4, 1),
        (5, 2),
        (9, 2),
        (10, 3),
        (15, 4),
    ],
)
def test_calculate_level(wins: int, expected_level: int) -> None:
    assert calculate_level(wins) == expected_level


# ==================== Online Achievements ====================


@pytest.mark.django_db
def test_first_online_win_unlocks_first_win(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    play_online_match(player1, player2)

    assert achievement_codes(player1) == {"first_win"}
    assert achievement_codes(player2) == set()


@pytest.mark.django_db
def test_first_online_loss_does_not_unlock_achievement(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    play_online_match(player1, player2, player1_wins=False)

    assert achievement_codes(player1) == set()
    assert achievement_codes(player2) == {"first_win"}


@pytest.mark.django_db
def test_tenth_online_win_unlocks_champion(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    for _ in range(9):
        play_online_match(player1, player2)

    assert achievement_codes(player1) == {"first_win"}

    play_online_match(player1, player2)

    assert achievement_codes(player1) == {
        "first_win",
        "champion",
        "dedicated",
    }

    assert achievement_codes(player2) == {"dedicated"}


@pytest.mark.django_db
def test_tenth_online_match_unlocks_dedicated(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    for _ in range(9):
        play_online_match(player1, player2, player1_wins=False)

    assert achievement_codes(player1) == set()

    play_online_match(player1, player2, player1_wins=False)

    assert achievement_codes(player1) == {"dedicated"}
    assert achievement_codes(player2) == {
        "first_win",
        "champion",
        "dedicated",
    }


@pytest.mark.django_db
def test_online_wins_and_losses_together_unlock_dedicated(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    for _ in range(5):
        play_online_match(player1, player2)

    for _ in range(5):
        play_online_match(player1, player2, player1_wins=False)

    assert achievement_codes(player1) == {"first_win", "dedicated"}
    assert achievement_codes(player2) == {"first_win", "dedicated"}


@pytest.mark.django_db
def test_online_forfeit_unlocks_first_win(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    match = create_match(player1, player2, Match.PlayMode.ONLINE)

    finish_match(
        match_id=match.pk,
        score1=11,
        score2=5,
        end_reason=Match.EndReason.FORFEIT,
        winner_slot=2,
    )

    assert achievement_codes(player1) == set()
    assert achievement_codes(player2) == {"first_win"}


# ==================== AI Achievements ====================


@pytest.mark.django_db
def test_first_ai_win_unlocks_ai_slayer(
    players: tuple[User, User],
) -> None:
    player1, _ = players

    play_ai_match(player1)

    assert achievement_codes(player1) == {"ai_slayer"}
    assert not PlayerStats.objects.filter(user=player1).exists()


@pytest.mark.django_db
def test_fifth_ai_win_unlocks_bot_hunter(
    players: tuple[User, User],
) -> None:
    player1, _ = players

    for _ in range(4):
        play_ai_match(player1)

    assert achievement_codes(player1) == {"ai_slayer"}

    play_ai_match(player1)

    assert achievement_codes(player1) == {"ai_slayer", "bot_hunter"}
    assert not PlayerStats.objects.filter(user=player1).exists()


@pytest.mark.django_db
def test_losing_against_ai_does_not_unlock_achievements(
    players: tuple[User, User],
) -> None:
    player1, _ = players

    for _ in range(5):
        play_ai_match(player1, player_wins=False)

    assert achievement_codes(player1) == set()
    assert not PlayerStats.objects.filter(user=player1).exists()


# ==================== Local and Guest Matches ====================


@pytest.mark.django_db
def test_local_multiplayer_does_not_unlock_achievements(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    for _ in range(10):
        match = create_match(player1, player2, Match.PlayMode.LOCAL)

        finish_match(
            match_id=match.pk,
            score1=11,
            score2=5,
            end_reason=Match.EndReason.SCORE,
        )

    assert achievement_codes(player1) == set()
    assert achievement_codes(player2) == set()
    assert not PlayerStats.objects.filter(user=player1).exists()


@pytest.mark.django_db
def test_guest_winning_against_ai_does_not_unlock_achievements() -> None:
    guest = MatchParticipant(
        player_type=MatchPlayer.PlayerType.GUEST,
        guest_name="Guest Player",
    )
    ai = MatchParticipant(player_type=MatchPlayer.PlayerType.AI)

    match = create_match(guest, ai, Match.PlayMode.LOCAL)

    finish_match(
        match_id=match.pk,
        score1=11,
        score2=5,
        end_reason=Match.EndReason.SCORE,
    )

    assert UserAchievement.objects.count() == 0
    assert PlayerStats.objects.count() == 0


# ==================== Duplicate and Cancelled Matches ====================


@pytest.mark.django_db
def test_achievement_is_not_unlocked_twice(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    play_online_match(player1, player2)
    play_online_match(player1, player2)

    assert (
        UserAchievement.objects.filter(
            user=player1,
            achievement__code="first_win",
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_unlock_achievement_is_idempotent(
    players: tuple[User, User],
) -> None:
    player1, _ = players

    unlock_achievement(player1.pk, "first_win")
    unlock_achievement(player1.pk, "first_win")

    assert achievement_codes(player1) == {"first_win"}
    assert UserAchievement.objects.filter(user=player1).count() == 1


@pytest.mark.django_db
def test_finishing_same_match_twice_does_not_duplicate_achievements(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    match = create_match(player1, player2, Match.PlayMode.ONLINE)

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

    stats = PlayerStats.objects.get(user=player1)

    assert stats.wins == 1
    assert achievement_codes(player1) == {"first_win"}


@pytest.mark.django_db
def test_cancelled_match_does_not_unlock_achievements(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    match = create_match(player1, player2, Match.PlayMode.ONLINE)
    cancel_match(match.pk)

    assert achievement_codes(player1) == set()
    assert achievement_codes(player2) == set()
    assert PlayerStats.objects.count() == 0


# ==================== Separation of Online and AI ====================


@pytest.mark.django_db
def test_ai_wins_do_not_count_towards_online_achievements(
    players: tuple[User, User],
) -> None:
    player1, _ = players

    for _ in range(10):
        play_ai_match(player1)

    assert achievement_codes(player1) == {"ai_slayer", "bot_hunter"}
    assert not PlayerStats.objects.filter(user=player1).exists()
    assert calculate_level(0) == 1


@pytest.mark.django_db
def test_online_wins_do_not_count_towards_ai_achievements(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    for _ in range(10):
        play_online_match(player1, player2)

    assert achievement_codes(player1) == {
        "first_win",
        "champion",
        "dedicated",
    }

    assert "ai_slayer" not in achievement_codes(player1)
    assert "bot_hunter" not in achievement_codes(player1)


@pytest.mark.django_db
def test_online_wins_increase_level_but_ai_wins_do_not(
    players: tuple[User, User],
) -> None:
    player1, player2 = players

    for _ in range(5):
        play_online_match(player1, player2)

    stats = PlayerStats.objects.get(user=player1)

    assert stats.wins == 5
    assert calculate_level(stats.wins) == 2

    for _ in range(5):
        play_ai_match(player1)

    stats.refresh_from_db()

    assert stats.wins == 5
    assert calculate_level(stats.wins) == 2
    assert {"ai_slayer", "bot_hunter"} <= achievement_codes(player1)


@pytest.mark.django_db
def test_missing_achievement_row_does_not_block_match_save(
    players: tuple[User, User],
) -> None:
    player1, player2 = players
    Achievement.objects.filter(code="first_win").delete()

    play_online_match(player1, player2)

    assert PlayerStats.objects.get(user=player1).wins == 1
    assert achievement_codes(player1) == set()
