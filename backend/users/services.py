from dataclasses import dataclass

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from users.achievements import unlock_ai_achievements, unlock_online_achievements
from users.models import Match, MatchPlayer, PlayerStats, User
from users.tournaments import advance_winner, begin_match


@dataclass(frozen=True)
class MatchParticipant:
    player_type: str
    user: User | None = None
    guest_name: str | None = None


def validate_participant(participant: MatchParticipant) -> None:
    """Validate the participant's type and identity."""

    if participant.player_type == MatchPlayer.PlayerType.USER:
        if participant.user is None or participant.user.pk is None:
            raise ValueError("Registered player must have a saved user")

        if not participant.user.is_active:
            raise ValueError("Inactive users cannot participate in matches")

        if participant.guest_name is not None:
            raise ValueError("Registered player cannot have a guest name")

    elif participant.player_type == MatchPlayer.PlayerType.GUEST:
        if participant.user is not None or not participant.guest_name:
            raise ValueError("Guest must have a name and no user")

    elif participant.player_type == MatchPlayer.PlayerType.AI:
        if participant.user is not None or participant.guest_name is not None:
            raise ValueError("AI cannot have a user or guest name")

    else:
        raise ValueError("Invalid player type")


@transaction.atomic
def create_match(
    player1: User | MatchParticipant,
    player2: User | MatchParticipant,
    play_mode: str,
) -> Match:
    """Create a match between registered users, guests, or AI."""

    # Normalize registered users to MatchParticipant objects.
    if isinstance(player1, User):
        player1 = MatchParticipant(
            player_type=MatchPlayer.PlayerType.USER,
            user=player1,
        )

    if isinstance(player2, User):
        player2 = MatchParticipant(
            player_type=MatchPlayer.PlayerType.USER,
            user=player2,
        )

    # Validate participant identities.
    validate_participant(player1)
    validate_participant(player2)

    # Prevent registered users from playing against themselves.
    if player1.user is not None and player2.user is not None and player1.user.pk == player2.user.pk:
        raise ValueError("A user cannot play against themselves")

    # AI vs AI is not allowed.
    if (
        player1.player_type == MatchPlayer.PlayerType.AI
        and player2.player_type == MatchPlayer.PlayerType.AI
    ):
        raise ValueError("Two AI opponents are not supported")

    # Validate play and game modes.
    if play_mode not in Match.PlayMode.values:
        raise ValueError("Invalid play mode")

    has_ai = (
        player1.player_type == MatchPlayer.PlayerType.AI
        or player2.player_type == MatchPlayer.PlayerType.AI
    )

    game_mode = Match.GameMode.SINGLE_PLAYER if has_ai else Match.GameMode.MULTIPLAYER

    if has_ai and play_mode != Match.PlayMode.LOCAL:
        raise ValueError("AI matches must be local")

    # Online matches require two registered users.
    if play_mode == Match.PlayMode.ONLINE:
        if (
            player1.player_type != MatchPlayer.PlayerType.USER
            or player2.player_type != MatchPlayer.PlayerType.USER
        ):
            raise ValueError("Online matches require two registered users")

    # Create the match.
    match = Match.objects.create(
        play_mode=play_mode,
        game_mode=game_mode,
        status=Match.Status.IN_PROGRESS,
        started_at=timezone.now(),
    )

    # Add both participants in slot order.
    for slot, participant in enumerate((player1, player2), start=1):
        MatchPlayer.objects.create(
            match=match,
            slot=slot,
            player_type=participant.player_type,
            user=participant.user,
            guest_name=participant.guest_name,
        )

    return match


@transaction.atomic
def finish_match(
    match_id: int,
    score1: int,
    score2: int,
    end_reason: str,
    winner_slot: int | None = None,
) -> Match:
    """Finish a match and update results, statistics, and achievements."""

    if score1 < 0 or score2 < 0:
        raise ValueError("Scores cannot be negative")

    if end_reason == Match.EndReason.SCORE:
        if score1 == score2:
            raise ValueError("A finished match must have a winner")

        if winner_slot is not None:
            raise ValueError("Winner is determined by score")

        winner_slot = 1 if score1 > score2 else 2

    elif end_reason == Match.EndReason.FORFEIT:
        # The game loop determines the winner after a player forfeits.
        # The winner may have a lower score, so we use winner_slot instead.
        if winner_slot not in (1, 2):
            raise ValueError("Forfeit requires a valid winner slot")

    else:
        raise ValueError("Invalid end reason")

    # Lock the match to prevent simultaneous completion attempts.
    match = Match.objects.select_for_update().get(pk=match_id)

    if match.status != Match.Status.IN_PROGRESS:
        raise ValueError("Match is not in progress")

    # Retrieve participants in slot order.
    players = list(MatchPlayer.objects.filter(match=match).order_by("slot"))

    if len(players) != 2 or [p.slot for p in players] != [1, 2]:
        raise ValueError("Match must have two participants")

    # Update scores and winner flags.
    players[0].score = score1
    players[0].is_winner = winner_slot == 1

    players[1].score = score2
    players[1].is_winner = winner_slot == 2

    MatchPlayer.objects.bulk_update(players, ["score", "is_winner"])

    # Mark the match as finished.
    match.status = Match.Status.FINISHED
    match.finished_at = timezone.now()
    match.end_reason = end_reason

    match.save(update_fields=["status", "finished_at", "end_reason"])

    # Update stats only for online multiplayer registered users.
    if match.play_mode == Match.PlayMode.ONLINE:
        registered_user_ids = sorted(
            player.user_id
            for player in players
            if player.player_type == MatchPlayer.PlayerType.USER and player.user_id is not None
        )

        for user_id in registered_user_ids:
            stats, _ = PlayerStats.objects.get_or_create(user_id=user_id)

            winner = next(player for player in players if player.user_id == user_id)

            field = "wins" if winner.is_winner else "losses"

            PlayerStats.objects.filter(pk=stats.pk).update(**{field: F(field) + 1})

            stats.refresh_from_db()

            unlock_online_achievements(
                user_id,
                stats.wins,
                stats.losses,
            )

    elif (
        match.play_mode == Match.PlayMode.LOCAL and match.game_mode == Match.GameMode.SINGLE_PLAYER
    ):
        ai_winner = next((player for player in players if player.is_winner), None)

        if (
            ai_winner is not None
            and ai_winner.player_type == MatchPlayer.PlayerType.USER
            and ai_winner.user_id is not None
        ):
            unlock_ai_achievements(ai_winner.user_id)

    advance_winner(match)
    return match


@transaction.atomic
def cancel_match(match_id: int) -> Match:
    """Cancel an unfinished match without updating player statistics."""

    match = Match.objects.select_for_update().get(pk=match_id)

    if match.status != Match.Status.IN_PROGRESS:
        raise ValueError("Match is not in progress")

    match.status = Match.Status.CANCELLED
    match.finished_at = timezone.now()

    match.save(update_fields=["status", "finished_at"])

    return match


@transaction.atomic
def forfeit_no_show(match_id: int, winner_slot: int) -> Match:
    """Give a pending match to the only player who showed up"""
    begin_match(match_id)
    return finish_match(match_id, 0, 0, Match.EndReason.FORFEIT, winner_slot=winner_slot)
