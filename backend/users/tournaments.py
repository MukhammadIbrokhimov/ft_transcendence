from django.db import transaction

from users.models import Match, MatchPlayer, Tournament, TournamentParticipant, User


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
        MatchPlayer.objects.create(
            match=match, slot=1, player_type=MatchPlayer.PlayerType.USER, user_id=pair[0]
        )
        MatchPlayer.objects.create(
            match=match, slot=2, player_type=MatchPlayer.PlayerType.USER, user_id=pair[1]
        )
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
