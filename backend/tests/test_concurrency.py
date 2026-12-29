from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from threading import Barrier, Lock

import pytest
from django.db import close_old_connections, transaction
from django.test import Client

from users.models import Friendship, Match, PlayerStats, User
from users.services import create_match, finish_match

# ==================== Helpers ====================


def run_concurrently[T](operations: list[Callable[[], T]]) -> list[T]:
    """Start operations together using separate database connections."""
    barrier = Barrier(len(operations) + 1)

    def worker(operation: Callable[[], T]) -> T:
        close_old_connections()
        try:
            barrier.wait(timeout=15)
            return operation()
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=len(operations)) as executor:
        futures = [executor.submit(worker, operation) for operation in operations]
        barrier.wait(timeout=15)
        return [future.result(timeout=30) for future in futures]


def create_user(name: str) -> User:
    """Create a registered test user."""
    return User.objects.create_user(
        username=name,
        email=f"{name}@example.com",
        display_name=name,
        password="testpass123",
    )


def finish_online_match(match_id: int) -> None:
    """Finish an online match with player one winning."""
    finish_match(
        match_id=match_id,
        score1=11,
        score2=5,
        end_reason=Match.EndReason.SCORE,
    )


# ==================== Match Concurrency ====================


@pytest.mark.django_db(transaction=True)
def test_two_matches_finishing_concurrently_update_stats() -> None:
    """Two different matches must both count towards the player's wins."""
    player = create_user("player")
    opponent1 = create_user("opponent1")
    opponent2 = create_user("opponent2")

    match1 = create_match(player, opponent1, Match.PlayMode.ONLINE)
    match2 = create_match(player, opponent2, Match.PlayMode.ONLINE)

    PlayerStats.objects.create(user=player)

    run_concurrently(
        [
            lambda: finish_online_match(match1.pk),
            lambda: finish_online_match(match2.pk),
        ]
    )

    stats = PlayerStats.objects.get(user=player)

    assert stats.wins == 2
    assert stats.losses == 0

    assert (
        Match.objects.filter(
            pk__in=[match1.pk, match2.pk],
            status=Match.Status.FINISHED,
        ).count()
        == 2
    )


@pytest.mark.django_db(transaction=True)
def test_same_match_finished_concurrently_counts_once() -> None:
    """Finishing the same match twice must not double-count its result."""
    player = create_user("player")
    opponent = create_user("opponent")

    match = create_match(player, opponent, Match.PlayMode.ONLINE)

    def attempt_finish() -> str:
        try:
            finish_online_match(match.pk)
            return "finished"
        except ValueError as exc:
            assert str(exc) == "Match is not in progress"
            return "already_finished"

    results = run_concurrently([attempt_finish, attempt_finish])

    assert sorted(results) == ["already_finished", "finished"]

    stats = PlayerStats.objects.get(user=player)
    opponent_stats = PlayerStats.objects.get(user=opponent)

    assert stats.wins == 1
    assert opponent_stats.losses == 1
    assert Match.objects.get(pk=match.pk).status == Match.Status.FINISHED


@pytest.mark.django_db(transaction=True)
def test_two_matches_create_player_stats_concurrently() -> None:
    """Concurrent first matches must not create duplicate or incorrect stats."""
    player = create_user("player")
    opponent1 = create_user("opponent1")
    opponent2 = create_user("opponent2")

    match1 = create_match(player, opponent1, Match.PlayMode.ONLINE)
    match2 = create_match(player, opponent2, Match.PlayMode.ONLINE)

    assert not PlayerStats.objects.filter(user=player).exists()

    run_concurrently(
        [
            lambda: finish_online_match(match1.pk),
            lambda: finish_online_match(match2.pk),
        ]
    )

    assert PlayerStats.objects.filter(user=player).count() == 1

    stats = PlayerStats.objects.get(user=player)

    assert stats.wins == 2
    assert stats.losses == 0


@pytest.mark.django_db(transaction=True)
def test_many_matches_finishing_concurrently_do_not_lose_updates() -> None:
    """All concurrent match results must be counted exactly once."""
    player = create_user("player")
    opponents = [create_user(f"opponent{i}") for i in range(8)]

    matches = [create_match(player, opponent, Match.PlayMode.ONLINE) for opponent in opponents]

    PlayerStats.objects.create(user=player)

    run_concurrently([partial(finish_online_match, match.pk) for match in matches])

    stats = PlayerStats.objects.get(user=player)

    assert stats.wins == 8
    assert stats.losses == 0

    assert (
        Match.objects.filter(
            pk__in=[match.pk for match in matches],
            status=Match.Status.FINISHED,
        ).count()
        == 8
    )

    assert sum(PlayerStats.objects.get(user=opponent).losses for opponent in opponents) == 8


# ==================== Friendship Concurrency ====================


@pytest.mark.django_db(transaction=True)
def test_same_friendship_created_concurrently_only_once() -> None:
    """Concurrent creation of the same pair must leave one friendship."""
    player1 = create_user("player1")
    player2 = create_user("player2")

    user_1_id, user_2_id = sorted([player1.pk, player2.pk])

    def add_friend() -> bool:
        with transaction.atomic():
            _, created = Friendship.objects.get_or_create(
                user_1_id=user_1_id,
                user_2_id=user_2_id,
            )
            return created

    results = run_concurrently([add_friend, add_friend])

    assert sorted(results) == [False, True]

    assert (
        Friendship.objects.filter(
            user_1_id=user_1_id,
            user_2_id=user_2_id,
        ).count()
        == 1
    )


@pytest.mark.django_db(transaction=True)
def test_concurrent_friend_requests_create_one_friendship(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two simultaneous friend requests create one friendship and notification."""
    ana = create_user("ana")
    bob = create_user("bob")

    notifications: list[int] = []
    lock = Lock()

    def fake_notify(user_id: int, kind: str, data: object) -> None:
        assert kind == "friend_added"
        with lock:
            notifications.append(user_id)

    monkeypatch.setattr("users.views.notify_user", fake_notify)

    client1 = Client()
    client2 = Client()

    client1.force_login(ana)
    client2.force_login(ana)

    url = f"/api/friends/{bob.pk}"

    responses = run_concurrently(
        [
            lambda: client1.post(url),
            lambda: client2.post(url),
        ]
    )

    assert sorted(response.status_code for response in responses) == [200, 201]

    assert Friendship.objects.count() == 1
    assert notifications == [bob.pk]


@pytest.mark.django_db(transaction=True)
def test_opposite_friend_requests_create_one_friendship(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Adding each other simultaneously must create one friendship."""
    ana = create_user("ana")
    bob = create_user("bob")

    notifications: list[int] = []
    lock = Lock()

    def fake_notify(user_id: int, kind: str, data: object) -> None:
        assert kind == "friend_added"
        with lock:
            notifications.append(user_id)

    monkeypatch.setattr("users.views.notify_user", fake_notify)

    ana_client = Client()
    bob_client = Client()

    ana_client.force_login(ana)
    bob_client.force_login(bob)

    responses = run_concurrently(
        [
            lambda: ana_client.post(f"/api/friends/{bob.pk}"),
            lambda: bob_client.post(f"/api/friends/{ana.pk}"),
        ]
    )

    assert sorted(response.status_code for response in responses) == [200, 201]

    assert Friendship.objects.count() == 1
    assert len(notifications) == 1
    assert notifications[0] in (ana.pk, bob.pk)


def signup_as(number: int) -> int:
    """Sign up a new user who shares their email with the other racers."""
    body = {
        "username": f"user{number}",
        "email": "same@b.com",
        "password": "Str0ng-pass",
        "display_name": f"User{number}",
    }
    r = Client().post("/api/auth/signup", body, content_type="application/json")
    return r.status_code


@pytest.mark.django_db(transaction=True)
def test_parallel_signups_with_the_same_email() -> None:
    """Parallel signups with one email give one 201 and the rest 400."""
    statuses = run_concurrently([partial(signup_as, n) for n in range(4)])
    assert sorted(statuses) == [201, 400, 400, 400]
