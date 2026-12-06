import pytest
from django.test import Client

from users.models import PlayerStats, User


@pytest.mark.django_db
def test_leaderboard_orders_players_correctly(client: Client) -> None:
    players = []

    for i, (wins, losses) in enumerate([(5, 2), (3, 1), (3, 1), (3, 4)]):
        user = User.objects.create_user(
            username=f"player{i}",
            email=f"player{i}@example.com",
            display_name=f"Player {i}",
            password="testpass123",
        )
        PlayerStats.objects.create(user=user, wins=wins, losses=losses)
        players.append(user)

    client.force_login(players[0])

    response = client.get("/api/leaderboard?page=1")

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 4
    assert [player["user_id"] for player in data["results"]] == [user.id for user in players]
    assert [player["rank"] for player in data["results"]] == [1, 2, 3, 4]
    assert [player["wins"] for player in data["results"]] == [5, 3, 3, 3]
    assert [player["losses"] for player in data["results"]] == [2, 1, 1, 4]
    assert [player["win_rate"] for player in data["results"]] == [
        71.43,
        75.0,
        75.0,
        42.86,
    ]


@pytest.mark.django_db
def test_leaderboard_pagination(client: Client) -> None:
    users = []

    for i in range(12):
        user = User.objects.create_user(
            username=f"player{i}",
            email=f"player{i}@example.com",
            display_name=f"Player {i}",
            password="testpass123",
        )
        PlayerStats.objects.create(user=user, wins=12 - i, losses=0)
        users.append(user)

    client.force_login(users[0])

    page1 = client.get("/api/leaderboard?page=1")
    page2 = client.get("/api/leaderboard?page=2")

    assert page1.status_code == 200
    assert page2.status_code == 200

    data1 = page1.json()
    data2 = page2.json()

    assert data1["count"] == 12
    assert data2["count"] == 12

    assert len(data1["results"]) == 10
    assert len(data2["results"]) == 2

    assert data1["next"] is not None
    assert data1["previous"] is None
    assert data2["next"] is None
    assert data2["previous"] is not None

    assert [p["rank"] for p in data1["results"]] == list(range(1, 11))
    assert [p["rank"] for p in data2["results"]] == [11, 12]

    assert [p["user_id"] for p in data1["results"]] == [user.id for user in users[:10]]
    assert [p["user_id"] for p in data2["results"]] == [user.id for user in users[10:]]


@pytest.mark.django_db
def test_leaderboard_stable_order_on_page_boundary(client: Client) -> None:
    users = []

    for i in range(12):
        user = User.objects.create_user(
            username=f"player{i}",
            email=f"player{i}@example.com",
            display_name=f"Player {i}",
            password="testpass123",
        )
        # Every player has identical results.
        PlayerStats.objects.create(user=user, wins=5, losses=2)
        users.append(user)

    client.force_login(users[0])

    page1 = client.get("/api/leaderboard?page=1")
    page2 = client.get("/api/leaderboard?page=2")

    assert page1.status_code == 200
    assert page2.status_code == 200

    all_results = page1.json()["results"] + page2.json()["results"]

    assert [p["user_id"] for p in all_results] == sorted(user.id for user in users)
    assert [p["rank"] for p in all_results] == list(range(1, 13))


@pytest.mark.django_db
def test_leaderboard_excludes_unranked_players(client: Client) -> None:
    ranked_user = User.objects.create_user(
        username="ranked",
        email="ranked@example.com",
        display_name="Ranked",
        password="testpass123",
    )
    unranked_user = User.objects.create_user(
        username="unranked",
        email="unranked@example.com",
        display_name="Unranked",
        password="testpass123",
    )

    PlayerStats.objects.create(user=ranked_user, wins=0, losses=1)
    PlayerStats.objects.create(user=unranked_user, wins=0, losses=0)

    client.force_login(ranked_user)

    response = client.get("/api/leaderboard")

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["results"][0]["user_id"] == ranked_user.id


@pytest.mark.django_db
def test_leaderboard_empty(client: Client) -> None:
    user = User.objects.create_user(
        username="player",
        email="player@example.com",
        display_name="Player",
        password="testpass123",
    )
    client.force_login(user)

    response = client.get("/api/leaderboard")

    assert response.status_code == 200
    assert response.json() == {
        "count": 0,
        "next": None,
        "previous": None,
        "results": [],
    }


@pytest.mark.django_db
def test_leaderboard_requires_authentication(client: Client) -> None:
    response = client.get("/api/leaderboard")

    assert response.status_code == 403


@pytest.mark.django_db
def test_leaderboard_invalid_page(client: Client) -> None:
    user = User.objects.create_user(
        username="player",
        email="player@example.com",
        display_name="Player",
        password="testpass123",
    )
    PlayerStats.objects.create(user=user, wins=1, losses=0)
    client.force_login(user)

    response = client.get("/api/leaderboard?page=999")

    assert response.status_code == 404
