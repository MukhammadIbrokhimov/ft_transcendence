from functools import partial
from typing import Any

from django.db import transaction
from django.utils import timezone

from notifications.service import notify_user
from users.models import Match, MatchPlayer, Tournament, TournamentParticipant, User


def _notify_all(user_ids: list[int], kind: str, data: dict[str, Any]) -> None:
    for user_id in user_ids:
        notify_user(user_id, kind, data)


def first_round(players: list[int]) -> list[tuple[int, int]]:
    pairs: list[tuple[int, int]] = []
    for i in range(0, len(players), 2):
        pairs.append((players[i], players[i + 1]))
    return pairs


def round_sizes(number_of_players: int) -> list[int]:
    sizes: list[int] = []
    matches = number_of_players // 2
    while matches >= 1:
        sizes.append(matches)
        matches //= 2
    return sizes


@transaction.atomic
def start_tournament(tournament: Tournament) -> None:
    tournament = Tournament.objects.select_for_update().get(pk=tournament.pk)
    if tournament.participants.count() != tournament.number_of_players:
        raise ValueError("Tournament is not full yet")
    if tournament.state != Tournament.State.CLOSED_REGISTRATION:
        raise ValueError("Tournament cannot be started")
    players = list(
        TournamentParticipant.objects.filter(tournament=tournament)
        .order_by("registered_at", "id")
        .values_list("user_id", flat=True)
    )
    sizes = round_sizes(tournament.number_of_players)
    later_round: list[Match] = []
    for round_number in range(len(sizes), 0, -1):
        this_round: list[Match] = []
        for i in range(sizes[round_number - 1]):
            match = Match.objects.create(
                play_mode=Match.PlayMode.ONLINE,
                game_mode=Match.GameMode.MULTIPLAYER,
                tournament=tournament,
                round_number=round_number,
                next_match=later_round[i // 2] if later_round else None,
            )
            this_round.append(match)
        later_round = this_round
    for match, pair in zip(later_round, first_round(players), strict=True):
        data = {
            "tournament_id": tournament.id,
            "match_id": match.id,
            "round_number": match.round_number,
        }
        MatchPlayer.objects.create(
            match=match, slot=1, player_type=MatchPlayer.PlayerType.USER, user_id=pair[0]
        )
        MatchPlayer.objects.create(
            match=match, slot=2, player_type=MatchPlayer.PlayerType.USER, user_id=pair[1]
        )
        transaction.on_commit(partial(_notify_all, list(pair), "tournament_match_ready", data))
    tournament.state = Tournament.State.STARTED
    tournament.save()


@transaction.atomic
def join_tournament(tournament: Tournament, user: User) -> None:
    tournament = Tournament.objects.select_for_update().get(pk=tournament.pk)
    if tournament.state != Tournament.State.OPEN_REGISTRATION:
        raise ValueError("Tournament cannot be joined")
    if tournament.participants.filter(user=user).exists():
        raise ValueError("You already joined this tournament")
    TournamentParticipant.objects.create(
        tournament=tournament,
        user=user,
    )
    if tournament.participants.count() == tournament.number_of_players:
        tournament.state = Tournament.State.CLOSED_REGISTRATION
        tournament.save()


def advance_winner(finished_match: Match) -> None:
    tournament = finished_match.tournament
    if tournament is None:
        return
    winner = finished_match.players.get(is_winner=True)
    if finished_match.next_match_id is None:
        tournament.state = Tournament.State.FINISHED
        tournament.winner_user_id = winner.user_id
        tournament.save()
        data = {"tournament_id": tournament.id, "winner_id": winner.user_id}
        user_ids = list(tournament.participants.values_list("user_id", flat=True))
        transaction.on_commit(lambda: _notify_all(user_ids, "tournament_finished", data))
        return
    next_match = finished_match.next_match
    assert next_match is not None
    previous = list(next_match.previous_matches.order_by("id").values_list("id", flat=True))
    slot = 1 if previous[0] == finished_match.pk else 2
    MatchPlayer.objects.create(
        match=next_match,
        slot=slot,
        player_type=MatchPlayer.PlayerType.USER,
        user_id=winner.user_id,
    )
    if next_match.players.count() == 2:
        data = {
            "tournament_id": tournament.id,
            "match_id": next_match.id,
            "round_number": next_match.round_number,
        }
        user_ids = list(next_match.players.order_by("slot").values_list("user_id", flat=True))
        transaction.on_commit(lambda: _notify_all(user_ids, "tournament_match_ready", data))


def player_slot(match_id: int, user: User) -> int:
    try:
        match = Match.objects.get(pk=match_id)
    except Match.DoesNotExist:
        raise ValueError("Cannot join this match") from None
    if match.tournament_id is None or match.status != Match.Status.PENDING:
        raise ValueError("Cannot join this match")
    seat = match.players.filter(user=user).first()
    if match.players.count() != 2 or seat is None:
        raise ValueError("Cannot join this match")
    return seat.slot


@transaction.atomic
def begin_match(match_id: int) -> None:
    match = Match.objects.select_for_update().get(pk=match_id)
    if match.status != Match.Status.PENDING:
        raise ValueError("Match cannot be started")
    match.status = Match.Status.IN_PROGRESS
    match.started_at = timezone.now()
    match.save()
