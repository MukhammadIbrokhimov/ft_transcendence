from django.db import transaction
from django.utils import timezone

from users.models import Match, MatchPlayer, User


@transaction.atomic
def create_match(player1: User, player2: User) -> Match:
    """Create an online match between two registered users."""
    if player1.pk is None or player2.pk is None:
        raise ValueError("Both players must be saved users")

    if player1.pk == player2.pk:
        raise ValueError("A user cannot play against themselves")

    match = Match.objects.create(
        play_mode=Match.PlayMode.ONLINE,
        game_mode=Match.GameMode.MULTIPLAYER,
        status=Match.Status.IN_PROGRESS,
        started_at=timezone.now(),
    )

    MatchPlayer.objects.create(
        match=match,
        user=player1,
        slot=1,
        player_type=MatchPlayer.PlayerType.USER,
    )

    MatchPlayer.objects.create(
        match=match,
        user=player2,
        slot=2,
        player_type=MatchPlayer.PlayerType.USER,
    )

    return match


@transaction.atomic
def finish_match(match_id: int, score1: int, score2: int) -> Match:
    """Finish a match and save its final scores and winner."""
    if score1 < 0 or score2 < 0:
        raise ValueError("Scores cannot be negative")

    if score1 == score2:
        raise ValueError("A finished match must have a winner")

    match = Match.objects.select_for_update().get(pk=match_id)

    if match.status != Match.Status.IN_PROGRESS:
        raise ValueError("Match is not in progress")

    players = list(MatchPlayer.objects.filter(match=match).order_by("slot"))

    if len(players) != 2 or [p.slot for p in players] != [1, 2]:
        raise ValueError("Match must have two participants")

    players[0].score = score1
    players[0].is_winner = score1 > score2
    players[1].score = score2
    players[1].is_winner = score2 > score1

    MatchPlayer.objects.bulk_update(players, ["score", "is_winner"])

    match.status = Match.Status.FINISHED
    match.finished_at = timezone.now()
    match.end_reason = Match.EndReason.SCORE
    match.save(update_fields=["status", "finished_at", "end_reason"])

    return match
