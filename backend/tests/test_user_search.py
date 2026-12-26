import pytest
from django.test import Client

from users.models import User


@pytest.fixture
def ana(db: None) -> User:
    return User.objects.create_user(
        username="ana", email="ana@b.com", password="secret123", display_name="AnaQueen"
    )


@pytest.fixture
def bob(db: None) -> User:
    return User.objects.create_user(
        username="bob", email="bob@b.com", password="secret123", display_name="BobBlocker"
    )


@pytest.fixture
def charlie(db: None) -> User:
    return User.objects.create_user(
        username="charlie", email="charlie@c.com", password="secret123", display_name="ThanosDoom"
    )


@pytest.fixture
def ana_client(client: Client, ana: User) -> Client:
    client.force_login(ana)
    return client


def test_user_search_ignores_spaces(ana_client: Client, bob: User) -> None:
    r = ana_client.get("/api/users?search=%20%20bo%20%20")
    assert r.status_code == 200
    assert [u["username"] for u in r.json()] == ["bob"]


def test_one_letter_returns_nothing(ana_client: Client, bob: User) -> None:
    r = ana_client.get("/api/users?search=b")
    assert r.status_code == 200
    assert r.json() == []


def test_finds_by_username(ana_client: Client, charlie: User) -> None:
    r = ana_client.get("/api/users?search=char")
    assert r.status_code == 200
    assert [u["username"] for u in r.json()] == ["charlie"]


def test_finds_by_display_name(ana_client: Client, charlie: User) -> None:
    r = ana_client.get("/api/users?search=Thano")
    assert r.status_code == 200
    assert [u["username"] for u in r.json()] == ["charlie"]


def test_doesnt_find_same_user(ana_client: Client) -> None:
    r = ana_client.get("/api/users?search=an")
    assert r.status_code == 200
    assert r.json() == []


def test_gives_ordered_by_username_list(ana_client: Client, bob: User) -> None:
    User.objects.create_user(
        username="boab", email="boab@boab.com", password="secret123", display_name="boabthebold"
    )
    r = ana_client.get("/api/users?search=bo")
    assert r.status_code == 200
    assert [u["username"] for u in r.json()] == ["boab", "bob"]


def test_is_case_insensitive(ana_client: Client, bob: User) -> None:
    r = ana_client.get("/api/users?search=BO")
    assert r.status_code == 200
    assert [u["username"] for u in r.json()] == ["bob"]


def test_inactives_do_not_appear(ana_client: Client, bob: User) -> None:
    bob.is_active = False
    bob.save()
    r = ana_client.get("/api/users?search=bo")
    assert r.status_code == 200
    assert r.json() == []


def test_shows_max_10_users(ana_client: Client) -> None:
    for i in range(15):
        User.objects.create_user(
            username=f"user{i}",
            email=f"user{i}@user.com",
            password="secret123",
            display_name=f"user{i}",
        )
    r = ana_client.get("/api/users?search=use")
    assert r.status_code == 200
    assert len(r.json()) == 10


def test_anonymous_returns_403(client: Client) -> None:
    r = client.get("/api/users?search=an")

    assert r.status_code == 403
