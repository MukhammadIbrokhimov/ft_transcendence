import pytest
from django.core.management import call_command
from django.db.models import Sum

from users.models import Friendship, Match, PlayerStats, User


@pytest.mark.django_db
def test_seed_is_idempotent() -> None:
    expected_counts = {
        "users": 10,
        "friendships": 7,
        "matches": 11,
        "player_stats": 6,
    }

    for _ in range(2):
        call_command("seed")

        actual_counts = {
            "users": User.objects.count(),
            "friendships": Friendship.objects.count(),
            "matches": Match.objects.count(),
            "player_stats": PlayerStats.objects.count(),
        }

        assert actual_counts == expected_counts

        assert PlayerStats.objects.aggregate(
            total_wins=Sum("wins"),
            total_losses=Sum("losses"),
        ) == {
            "total_wins": 3,
            "total_losses": 3,
        }
