from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Sum
from django.test import override_settings

from users.management.commands.seed import USERS
from users.models import Friendship, Match, PlayerStats, User


@pytest.mark.django_db
@override_settings(DEBUG=True)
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


@pytest.mark.django_db
@override_settings(DEBUG=False)
def test_seed_requires_debug() -> None:
    with pytest.raises(CommandError, match="Seeding is only allowed when DEBUG=True"):
        call_command("seed")

    assert User.objects.count() == 0


@pytest.mark.django_db
@override_settings(DEBUG=True)
def test_seed_generates_passwords_only_for_new_users() -> None:
    passwords = [f"test-password-{i}" for i in range(len(USERS))]

    with patch(
        "users.management.commands.seed.secrets.token_urlsafe",
        side_effect=passwords,
    ) as generate_password:
        call_command("seed")

        assert generate_password.call_count == len(USERS)

        for data, password in zip(USERS, passwords, strict=True):
            user = User.objects.get(username=data["username"])
            assert user.check_password(password)

        call_command("seed")

        assert generate_password.call_count == len(USERS)

        for data, password in zip(USERS, passwords, strict=True):
            user = User.objects.get(username=data["username"])
            assert user.check_password(password)
