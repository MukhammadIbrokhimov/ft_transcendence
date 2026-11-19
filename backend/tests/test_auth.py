from django.test import Client

from users.models import User


def make_user() -> User:
    return User.objects.create_user(username="ana", email="ana@b.com", password="secret123")


def test_me_requires_login(client: Client, db: None) -> None:
    assert client.get("/api/auth/me").status_code == 403


def test_me_returns_user(client: Client, db: None) -> None:
    client.force_login(make_user())
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    assert r.json()["username"] == "ana"
    assert "password" not in r.json()
