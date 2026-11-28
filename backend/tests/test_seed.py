import pytest
from django.core.management import call_command

from users.models import Friendship, Match, User


@pytest.mark.django_db
def test_seed_is_idempotent() -> None:
    expected_counts = {
        "users": 10,
        "friendships": 7,
        "matches": 11,
    }

    for _ in range(2):
        call_command("seed")

        actual_counts = {
            "users": User.objects.count(),
            "friendships": Friendship.objects.count(),
            "matches": Match.objects.count(),
        }

        assert actual_counts == expected_counts
