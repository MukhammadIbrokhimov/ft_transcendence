import pytest
from django.test import Client

from users.models import User


def send_5_requests(client: Client, url: str, addr: str) -> None:
    for _ in range(5):
        client.post(url, "{}", content_type="application/json", REMOTE_ADDR=addr)


@pytest.mark.parametrize("url", ["/api/auth/login", "/api/auth/signup"])
def test_sixth_try_is_429(client: Client, db: None, url: str) -> None:
    for _ in range(5):
        r = client.post(url, "{}", content_type="application/json")
        assert r.status_code != 429
    r = client.post(url, "{}", content_type="application/json")
    assert r.status_code == 429


@pytest.mark.parametrize("url", ["/api/auth/login", "/api/auth/signup"])
def test_limit_is_per_ip(client: Client, db: None, url: str) -> None:
    send_5_requests(client, url, "1.1.1.1")
    r = client.post(url, "{}", content_type="application/json", REMOTE_ADDR="2.2.2.2")
    assert r.status_code != 429


@pytest.mark.parametrize("url", ["/api/auth/login", "/api/auth/signup"])
def test_fake_forwarded_for_does_not_reset_the_limit(client: Client, db: None, url: str) -> None:
    for i in range(5):
        client.post(
            url, "{}", content_type="application/json", HTTP_X_FORWARDED_FOR=f"9.9.9.{i}, 1.1.1.1"
        )
    r = client.post(
        url, "{}", content_type="application/json", HTTP_X_FORWARDED_FOR="8.8.8.8, 1.1.1.1"
    )
    assert r.status_code == 429


def test_signup_and_login_share_the_limit(client: Client, db: None) -> None:
    for _ in range(5):
        client.post("/api/auth/login", "{}", content_type="application/json")
    r = client.post("/api/auth/signup", "{}", content_type="application/json")
    assert r.status_code == 429


@pytest.mark.parametrize("url", ["/api/auth/login", "/api/auth/signup"])
def test_logged_in_users_are_limited_too(client: Client, db: None, url: str) -> None:
    ana = User.objects.create_user(
        username="ana",
        email="a@ana.com",
        password="x",
        display_name="AnaQueen",
    )
    client.force_login(ana)
    send_5_requests(client, url, "127.0.0.1")
    r = client.post(url, "{}", content_type="application/json")
    assert r.status_code == 429
