from django.db.models import Q, QuerySet

from users.models import PlayerStats

RANK_ORDER = ("-wins", "losses", "user_id")


def ranked_player_stats() -> QuerySet[PlayerStats]:
    return PlayerStats.objects.exclude(
        wins=0,
        losses=0,
    ).order_by(*RANK_ORDER)


def get_player_rank(user_id: int, wins: int, losses: int) -> int | None:
    if wins + losses == 0:
        return None

    higher_ranked = (
        ranked_player_stats()
        .filter(
            Q(wins__gt=wins)
            | Q(wins=wins, losses__lt=losses)
            | Q(wins=wins, losses=losses, user_id__lt=user_id)
        )
        .count()
    )

    return higher_ranked + 1
