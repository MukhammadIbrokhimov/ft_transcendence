from typing import Any

import pytest
from django.test import Client

from users.models import User

GOOD_LOGIN = {
    "email": "new@b.com",
    "password": "Str0ng-pass",
}


@pytest.fixture
def ana(db: None) -> User:
    return User.objects.create_user(
        username="ana", email="ana@a.com", password="secret123", display_name="AnaQueen"
    )


@pytest.fixture
def ana_client(client: Client, ana: User) -> Client:
    client.force_login(ana)
    return client


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("post", "/api/auth/signup"),
        ("post", "/api/auth/login"),
        ("post", "/api/tournaments"),
        ("patch", "/api/users/me"),
    ],
)
def test_malformed_json_is_400(ana_client: Client, db: None, method: str, url: str) -> None:
    r = getattr(ana_client, method)(url, "{not json", content_type="application/json")
    assert r.status_code == 400
    detail = r.json()["detail"]
    assert detail.startswith("JSON parse error")


@pytest.mark.parametrize("field", ["email", "password"])
def test_login_rejects_missing_field(client: Client, db: None, field: str) -> None:
    data = {key: value for key, value in GOOD_LOGIN.items() if key != field}
    r = client.post("/api/auth/login", data, content_type="application/json")
    assert r.status_code == 400
    assert field in r.json()


def test_display_name_too_long(ana_client: Client) -> None:
    r = ana_client.patch(
        "/api/users/me", {"display_name": "x" * 151}, content_type="application/json"
    )
    assert r.status_code == 400
    assert "display_name" in r.json()


@pytest.mark.parametrize(
    "body",
    [
        {"number_of_players": 4},
        {"name": "", "number_of_players": 4},
        {"name": "x" * 151, "number_of_players": 4},
        {"name": "cup", "number_of_players": "four"},
    ],
)
def test_tournament_with_incorrect_data(ana_client: Client, body: dict[str, Any]) -> None:
    r = ana_client.post("/api/tournaments", body, content_type="application/json")
    assert r.status_code == 400
