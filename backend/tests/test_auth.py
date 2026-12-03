import pytest
from django.test import Client

from users.models import User


def make_user() -> User:
    return User.objects.create_user(
        username="ana", email="ana@b.com", password="secret123", display_name="AnathePongQueen"
    )


def test_me_anonymous_is_204_with_empty_body(client: Client, db: None) -> None:
    r = client.get("/api/auth/me")
    assert r.status_code == 204
    assert r.content == b""


def test_me_returns_user(client: Client, db: None) -> None:
    client.force_login(make_user())
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    assert r.json()["username"] == "ana"
    assert "password" not in r.json()


def test_signup_creates_user_and_logs_in(client: Client, db: None) -> None:
    r = client.post(
        "/api/auth/signup",
        {
            "username": "ana",
            "email": "ana@db.com",
            "password": "Str0ng-pass!",
            "display_name": "AnathePongQueen",
        },
        content_type="application/json",
    )
    assert r.status_code == 201
    assert r.json()["username"] == "ana"
    assert "password" not in r.json()

    user = User.objects.get(username="ana")
    assert user.check_password("Str0ng-pass!")

    assert client.get("/api/auth/me").status_code == 200


def test_signup_rejects_duplicate_email(client: Client, db: None) -> None:
    make_user()
    r = client.post(
        "/api/auth/signup",
        {
            "username": "bob",
            "email": "ANA@b.com",
            "password": "Str0ng-pass",
            "display_name": "BobthePaddleKing",
        },
        content_type="application/json",
    )
    assert r.status_code == 400
    assert "email" in r.json()
    assert User.objects.count() == 1


def test_login_valid_credentials(client: Client, db: None) -> None:
    make_user()
    r = client.post(
        "/api/auth/login",
        {"email": "ana@b.com", "password": "secret123"},
        content_type="application/json",
    )
    assert r.status_code == 200
    assert r.json()["username"] == "ana"
    assert client.get("/api/auth/me").status_code == 200


def test_login_wrong_password(client: Client, db: None) -> None:
    make_user()
    r = client.post(
        "/api/auth/login",
        {"email": "ana@b.com", "password": "wrongpsw123"},
        content_type="application/json",
    )
    assert r.status_code == 400
    assert client.get("/api/auth/me").status_code == 204


def test_login_unknown_email(client: Client, db: None) -> None:
    make_user()
    r = client.post(
        "/api/auth/login",
        {"email": "nobody@b.com", "password": "secret123"},
        content_type="application/json",
    )
    assert r.status_code == 400
    assert r.json() == {"detail": "Invalid email or password"}


def test_logout_ends_session(client: Client, db: None) -> None:
    client.force_login(make_user())
    r = client.post("/api/auth/logout")
    assert r.status_code == 204
    assert client.get("/api/auth/me").status_code == 204


def test_logout_requires_login(client: Client, db: None) -> None:
    assert client.post("/api/auth/logout").status_code == 403


def test_csrf_sets_cookie(client: Client, db: None) -> None:
    r = client.get("/api/auth/csrf")
    assert r.status_code == 204
    assert "csrftoken" in r.cookies


def test_signup_rejects_username_in_other_case(client: Client, db: None) -> None:
    make_user()
    r = client.post(
        "/api/auth/signup",
        {
            "username": "Ana",
            "email": "other@b.com",
            "password": "Str0ng-pass!",
            "display_name": "AnatheSpinMaster",
        },
        content_type="application/json",
    )
    assert r.status_code == 400
    assert "username" in r.json()


def test_login_needs_csrf_token(db: None) -> None:
    make_user()
    browser = Client(enforce_csrf_checks=True)
    data = {"email": "ana@b.com", "password": "secret123"}
    r = browser.post("/api/auth/login", data, content_type="application/json")
    assert r.status_code == 403

    browser.get("/api/auth/csrf")
    token = browser.cookies["csrftoken"].value
    r = browser.post(
        "/api/auth/login", data, content_type="application/json", headers={"X-CSRFToken": token}
    )
    assert r.status_code == 200


def test_signup_needs_csrf_token(db: None) -> None:
    browser = Client(enforce_csrf_checks=True)
    r = browser.post(
        "/api/auth/signup",
        {
            "username": "bob",
            "email": "bob@b.com",
            "password": "Str0ng-pass!",
            "display_name": "BobthePaddleKing",
        },
        content_type="application/json",
    )
    assert r.status_code == 403
    assert User.objects.count() == 0


GOOD_SIGNUP = {
    "username": "newuser",
    "email": "new@b.com",
    "password": "Str0ng-pass",
    "display_name": "NewUserthePixelNinja",
}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("email", "not-an-email"),
        ("email", ""),
        ("email", "a" * 250 + "@b.com"),
        ("username", "a" * 151),
        ("username", "new user"),
        ("password", "Sh0rt!"),
        ("password", "password123"),
        ("password", "48291736"),
        ("password", "newuser123"),
        ("password", "x" * 129),
    ],
)
def test_signup_rejects_bad_input(client: Client, db: None, field: str, value: str) -> None:
    data = {**GOOD_SIGNUP, field: value}
    r = client.post("/api/auth/signup", data, content_type="application/json")
    assert r.status_code == 400
    assert field in r.json()
    assert User.objects.count() == 0


@pytest.mark.parametrize("field", ["username", "email", "password"])
def test_signup_rejects_missing_field(client: Client, db: None, field: str) -> None:
    data = {key: value for key, value in GOOD_SIGNUP.items() if key != field}
    r = client.post("/api/auth/signup", data, content_type="application/json")
    assert r.status_code == 400
    assert field in r.json()


@pytest.mark.parametrize(
    ("field", "value"), [("email", "a" * 250 + "@b.com"), ("password", "x" * 129)]
)
def test_login_rejects_too_long(client: Client, db: None, field: str, value: str) -> None:
    data = {"email": "ana@b.com", "password": "secret123", field: value}
    r = client.post("/api/auth/login", data, content_type="application/json")
    assert r.status_code == 400
    assert field in r.json()


def test_signup_returns_all_field_errors_at_once(client: Client, db: None) -> None:
    make_user()
    r = client.post(
        "/api/auth/signup",
        {
            "username": "newuser",
            "email": "ana@b.com",
            "password": "123",
            "display_name": "NewUserthePixelNinja",
        },
        content_type="application/json",
    )
    assert r.status_code == 400
    assert "email" in r.json()
    assert "password" in r.json()


def test_login_email_ignores_case(client: Client, db: None) -> None:
    make_user()
    r = client.post(
        "/api/auth/login",
        {
            "email": "ANA@b.com",
            "password": "secret123",
        },
        content_type="application/json",
    )
    assert r.status_code == 200
