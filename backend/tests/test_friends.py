from typing import Any

import pytest
from django.test import Client

from notifications.presence import tab_closed, tab_opened
from users.friends import accept_request, friends_ids, ordered_pair
from users.models import FriendRequest, Friendship, User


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
def ana_client(client: Client, ana: User) -> Client:
    client.force_login(ana)
    return client


def make_friends(a: User, b: User) -> None:
    user_1, user_2 = ordered_pair(a, b)
    Friendship.objects.create(user_1=user_1, user_2=user_2)


def send_request(sender: User, receiver: User) -> None:
    FriendRequest.objects.create(sender=sender, receiver=receiver)


def test_add_friend(ana_client: Client, ana: User, bob: User) -> None:
    r = ana_client.post(f"/api/friends/{bob.pk}")
    assert r.status_code == 201
    assert r.json() == {"status": "pending"}
    assert Friendship.objects.count() == 0
    assert FriendRequest.objects.count() == 1


def test_remove_friend(ana_client: Client, ana: User, bob: User) -> None:
    make_friends(ana, bob)
    r = ana_client.delete(f"/api/friends/{bob.pk}")
    assert r.status_code == 204
    assert Friendship.objects.count() == 0


def test_friend_list_is_mutual(client: Client, ana: User, bob: User) -> None:
    make_friends(ana, bob)

    client.force_login(bob)
    r = client.get("/api/friends")
    assert r.status_code == 200
    assert [u["username"] for u in r.json()] == ["ana"]


def test_add_friend_twice_is_noop(ana_client: Client, bob: User) -> None:
    ana_client.post(f"/api/friends/{bob.pk}")
    r = ana_client.post(f"/api/friends/{bob.pk}")
    assert r.status_code == 200
    assert r.json() == {"status": "pending"}
    assert FriendRequest.objects.count() == 1


def test_cannot_friend_yourself(ana_client: Client, ana: User) -> None:
    r = ana_client.post(f"/api/friends/{ana.pk}")
    assert r.status_code == 400
    assert Friendship.objects.count() == 0


def test_add_unknown_user(ana_client: Client) -> None:
    r = ana_client.post("/api/friends/9999")
    assert r.status_code == 404


def test_remove_non_friend_is_noop(ana_client: Client, bob: User) -> None:
    r = ana_client.delete(f"/api/friends/{bob.pk}")
    assert r.status_code == 204


def test_list_only_shows_my_friends(client: Client, ana: User, bob: User) -> None:
    carol = User.objects.create_user(
        username="carol", email="carol@b.com", password="secret123", display_name="Carol"
    )
    make_friends(bob, carol)

    client.force_login(ana)
    r = client.get("/api/friends")
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("get", "/api/friends"),
        ("post", "/api/friends/1"),
        ("delete", "/api/friends/1"),
        ("get", "/api/friends/requests"),
        ("post", "/api/friends/requests/1/accept"),
        ("post", "/api/friends/requests/1/decline"),
    ],
)
def test_friends_require_login(client: Client, db: None, method: str, url: str) -> None:
    r = getattr(client, method)(url)
    assert r.status_code == 403


def test_friends_responses_hide_email(ana_client: Client, ana: User, bob: User) -> None:
    make_friends(ana, bob)
    listed = ana_client.get("/api/friends")
    assert "email" not in listed.json()[0]


def test_adding_notifies_the_friend_once(
    ana_client: Client, ana: User, bob: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[tuple[int, str, dict[str, Any]]] = []

    def fake_notify(user_id: int, kind: str, data: dict[str, Any]) -> None:
        sent.append((user_id, kind, data))

    monkeypatch.setattr("users.views.notify_user", fake_notify)

    ana_client.post(f"/api/friends/{bob.pk}")
    ana_client.post(f"/api/friends/{bob.pk}")

    assert len(sent) == 1
    user_id, kind, data = sent[0]
    assert user_id == bob.pk
    assert kind == "friend_request"
    assert data["from"]["username"] == "ana"


def test_list_shows_who_is_online(ana_client: Client, ana: User, bob: User) -> None:
    make_friends(ana, bob)
    assert ana_client.get("/api/friends").json()[0]["online"] is False

    tab_opened(bob.pk)
    assert ana_client.get("/api/friends").json()[0]["online"] is True

    tab_closed(bob.pk)
    assert ana_client.get("/api/friends").json()[0]["online"] is False


def test_accept_request(ana_client: Client, ana: User, bob: User) -> None:
    send_request(bob, ana)
    r = ana_client.post(f"/api/friends/requests/{bob.pk}/accept")
    assert r.status_code == 201
    assert r.json() == {"status": "friends"}
    assert Friendship.objects.count() == 1
    assert FriendRequest.objects.count() == 0


def test_accept_without_request_is_404(ana_client: Client, bob: User) -> None:
    r = ana_client.post(f"/api/friends/requests/{bob.pk}/accept")
    assert r.status_code == 404
    assert Friendship.objects.count() == 0


def test_decline_request(ana_client: Client, ana: User, bob: User) -> None:
    send_request(bob, ana)
    r = ana_client.post(f"/api/friends/requests/{bob.pk}/decline")
    assert r.status_code == 204
    assert Friendship.objects.count() == 0
    assert FriendRequest.objects.count() == 0


def test_list_requests(ana_client: Client, ana: User, bob: User) -> None:
    carol = User.objects.create_user(
        username="carol", email="carol@b.com", password="secret123", display_name="Carol"
    )
    send_request(bob, ana)
    send_request(ana, carol)
    r = ana_client.get("/api/friends/requests")
    assert r.status_code == 200
    assert [u["username"] for u in r.json()["received"]] == ["bob"]
    assert [u["username"] for u in r.json()["sent"]] == ["carol"]


def test_adding_back_accepts(ana_client: Client, ana: User, bob: User) -> None:
    send_request(bob, ana)
    r = ana_client.post(f"/api/friends/{bob.pk}")
    assert r.status_code == 201
    assert r.json() == {"status": "friends"}
    assert Friendship.objects.count() == 1
    assert FriendRequest.objects.count() == 0


def test_delete_cancels_my_request(ana_client: Client, ana: User, bob: User) -> None:
    send_request(ana, bob)
    r = ana_client.delete(f"/api/friends/{bob.pk}")
    assert r.status_code == 204
    assert FriendRequest.objects.count() == 0


def test_presence_only_goes_to_accepted_friends(ana: User, bob: User) -> None:
    send_request(bob, ana)
    assert friends_ids(ana.pk) == []
    accept_request(bob, ana)
    assert friends_ids(ana.pk) == [bob.pk]


def test_full_flow(client: Client, ana: User, bob: User) -> None:
    client.force_login(ana)
    client.post(f"/api/friends/{bob.pk}")
    client.force_login(bob)
    client.post(f"/api/friends/requests/{ana.pk}/accept")
    r = client.get("/api/friends")
    assert [u["username"] for u in r.json()] == ["ana"]


def test_accept_notifies_the_sender(
    ana_client: Client, ana: User, bob: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[tuple[int, str, dict[str, Any]]] = []

    def fake_notify(user_id: int, kind: str, data: dict[str, Any]) -> None:
        sent.append((user_id, kind, data))

    monkeypatch.setattr("users.views.notify_user", fake_notify)
    send_request(bob, ana)
    ana_client.post(f"/api/friends/requests/{bob.pk}/accept")
    assert len(sent) == 1
    user_id, kind, data = sent[0]
    assert user_id == bob.pk
    assert kind == "friend_accepted"
    assert data["from"]["username"] == "ana"
