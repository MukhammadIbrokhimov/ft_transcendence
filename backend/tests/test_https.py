from django.test import Client, RequestFactory

from users.models import User


def test_proxied_request_builds_https_urls() -> None:
    # nginx terminates TLS, so Django only knows the scheme from X-Forwarded-Proto.
    request = RequestFactory().get(
        "/api/auth/github/callback", HTTP_X_FORWARDED_PROTO="https", HTTP_HOST="localhost:8443"
    )
    assert request.is_secure()
    assert request.build_absolute_uri() == "https://localhost:8443/api/auth/github/callback"


def test_request_without_forwarded_proto_is_not_secure() -> None:
    request = RequestFactory().get("/api/auth/github/callback", HTTP_HOST="localhost:8443")
    assert not request.is_secure()


def test_login_sets_secure_cookies(client: Client, db: None) -> None:
    User.objects.create_user(
        username="ana", email="ana@b.com", password="Str0ng-pass!", display_name="Ana"
    )
    client.get("/api/auth/csrf")
    r = client.post(
        "/api/auth/login",
        {"email": "ana@b.com", "password": "Str0ng-pass!"},
        content_type="application/json",
    )
    assert r.status_code == 200
    assert r.cookies["sessionid"]["secure"]
    assert r.cookies["sessionid"]["httponly"]
    assert client.cookies["csrftoken"]["secure"]
