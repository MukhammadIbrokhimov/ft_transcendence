from collections.abc import Iterator

import pytest
from django.test import Client, override_settings

from users import github
from users.github import GitHubUser
from users.models import User

ANA_GH = GitHubUser(id=12345, login="ana-gh", email="ana@example.com")


@pytest.fixture(autouse=True)
def github_app() -> Iterator[None]:
    with override_settings(GITHUB_CLIENT_ID="test-client-id"):
        yield


def fake_github(monkeypatch: pytest.MonkeyPatch, gh_user: GitHubUser) -> None:
    """Replace the two calls to GitHub, any code works and belongs to gh_user."""
    monkeypatch.setattr(github, "exchange_code", lambda code: "fake-token")
    monkeypatch.setattr(github, "fetch_user", lambda token: gh_user)


def start_login(client: Client) -> str:
    r = client.get("/api/auth/github/login")
    assert r.status_code == 302
    state: str = client.session["github_oauth_state"]
    return state


@pytest.mark.django_db
def test_login_redirects_to_github_with_state(client: Client) -> None:
    r = client.get("/api/auth/github/login")
    assert r.status_code == 302
    assert r["Location"].startswith("https://github.com/login/oauth/authorize?")
    state = client.session["github_oauth_state"]
    assert f"state={state}" in r["Location"]
    assert "client_id=test-client-id" in r["Location"]


@pytest.mark.django_db
def test_first_login_creates_the_user(client: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_github(monkeypatch, ANA_GH)
    state = start_login(client)

    r = client.get(f"/api/auth/github/callback?code=abc&state={state}")

    assert r.status_code == 302
    assert r["Location"] == "/profile"
    user = User.objects.get(github_id=12345)
    assert user.username == "ana-gh"
    assert user.email == "ana@example.com"
    assert not user.has_usable_password()
    assert client.get("/api/auth/me").json()["id"] == user.id


@pytest.mark.django_db
def test_later_logins_find_the_same_user(client: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_github(monkeypatch, ANA_GH)
    for _ in range(2):
        state = start_login(client)
        client.get(f"/api/auth/github/callback?code=abc&state={state}")
        client.post("/api/auth/logout")

    assert User.objects.filter(github_id=12345).count() == 1


@pytest.mark.django_db
def test_wrong_state_is_rejected(client: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_github(monkeypatch, ANA_GH)
    start_login(client)

    r = client.get("/api/auth/github/callback?code=abc&state=attacker-state")

    assert r["Location"] == "/login?github_error=state"
    assert not User.objects.exists()
    assert client.get("/api/auth/me").status_code == 204


@pytest.mark.django_db
def test_callback_without_login_first_is_rejected(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_github(monkeypatch, ANA_GH)
    r = client.get("/api/auth/github/callback?code=abc&state=anything")
    assert r["Location"] == "/login?github_error=state"


@pytest.mark.django_db
def test_taken_name_gets_a_number(client: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    User.objects.create_user(
        username="ana-gh", email="other@example.com", password="x", display_name="Other"
    )
    fake_github(monkeypatch, ANA_GH)
    state = start_login(client)

    client.get(f"/api/auth/github/callback?code=abc&state={state}")

    assert User.objects.get(github_id=12345).username == "ana-gh2"


@pytest.mark.django_db
def test_email_of_another_account_is_not_linked(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    User.objects.create_user(
        username="otherana-gh", email="ANA@example.com", password="x", display_name="RealAnaQueen"
    )
    fake_github(monkeypatch, ANA_GH)
    state = start_login(client)

    r = client.get(f"/api/auth/github/callback?code=abc&state={state}")

    assert r["Location"] == "/login?github_error=email_taken"
    assert not User.objects.filter(github_id=12345).exists()


@pytest.mark.django_db
def test_broken_github_reply_is_an_error(client: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    def reply_without_id(token: str) -> GitHubUser:
        raise KeyError("id")

    monkeypatch.setattr(github, "exchange_code", lambda code: "fake-token")
    monkeypatch.setattr(github, "fetch_user", reply_without_id)
    state = start_login(client)

    r = client.get(f"/api/auth/github/callback?code=abc&state={state}")

    assert r.status_code == 302
    assert r["Location"] == "/login?github_error=github"


@pytest.mark.django_db
def test_user_denied_access(client: Client) -> None:
    state = start_login(client)

    r = client.get(f"/api/auth/github/callback?error=access_denied&state={state}")

    assert r.status_code == 302
    assert r["Location"] == "/login?github_error=access_denied"
    assert "_auth_user_id" not in client.session
