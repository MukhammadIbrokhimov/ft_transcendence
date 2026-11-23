import pytest
from django.test import Client

from users.models import User


def test_two_users_can_signup(client: Client, db: None) -> None:
    for username, email, display_name in [
        ("ana", "ana@b.com", "AnathePongQueen"),
        ("bob", "bob@b.com", "BobthePaddleKing"),
    ]:
        response = client.post(
            "/api/auth/signup",
            {
                "username": username,
                "email": email,
                "display_name": display_name,
                "password": "Str0ng-pass!",
            },
            content_type="application/json",
        )

        assert response.status_code == 201

    assert User.objects.count() == 2
    assert User.objects.get(username="ana").display_name == "AnathePongQueen"
    assert User.objects.get(username="bob").display_name == "BobthePaddleKing"


def test_signup_rejects_duplicate_display_name(client: Client, db: None) -> None:
    User.objects.create_user(
        username="ana",
        email="ana@b.com",
        password="secret123",
        display_name="AnathePongQueen",
    )

    response = client.post(
        "/api/auth/signup",
        {
            "username": "bob",
            "email": "bob@b.com",
            "display_name": "ANATHEPONGQUEEN",
            "password": "Str0ng-pass!",
        },
        content_type="application/json",
    )

    assert response.status_code == 400
    assert "display_name" in response.json()
    assert User.objects.count() == 1


@pytest.mark.parametrize(
    "display_name",
    ["", "   ", None],
)
def test_signup_rejects_empty_display_name(
    client: Client, db: None, display_name: str | None
) -> None:
    response = client.post(
        "/api/auth/signup",
        {
            "username": "bob",
            "email": "bob@b.com",
            "display_name": display_name,
            "password": "Str0ng-pass!",
        },
        content_type="application/json",
    )

    assert response.status_code == 400
    assert "display_name" in response.json()
    assert User.objects.count() == 0


def test_signup_rejects_missing_display_name(client: Client, db: None) -> None:
    response = client.post(
        "/api/auth/signup",
        {
            "username": "bob",
            "email": "bob@b.com",
            "password": "Str0ng-pass!",
        },
        content_type="application/json",
    )

    assert response.status_code == 400
    assert "display_name" in response.json()
    assert User.objects.count() == 0


def test_signup_rejects_long_display_name(client: Client, db: None) -> None:
    response = client.post(
        "/api/auth/signup",
        {
            "username": "bob",
            "email": "bob@b.com",
            "display_name": "a" * 151,
            "password": "Str0ng-pass!",
        },
        content_type="application/json",
    )

    assert response.status_code == 400
    assert "display_name" in response.json()
    assert User.objects.count() == 0
