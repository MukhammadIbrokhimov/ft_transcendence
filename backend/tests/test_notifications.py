import asyncio
from collections.abc import Iterator
from datetime import datetime

import pytest
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.test import override_settings
from redis.exceptions import RedisError

from notifications import presence
from notifications.consumer import NotificationConsumer
from notifications.service import anotify_user, notify_user
from users.models import Friendship, User

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def in_memory_channel_layer() -> Iterator[None]:
    with override_settings(
        CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
    ):
        yield


def open_tab(user: User | AnonymousUser) -> WebsocketCommunicator:
    tab = WebsocketCommunicator(NotificationConsumer.as_asgi(), "/ws/notifications/")
    tab.scope["user"] = user
    return tab


ana = User(id=1, username="ana")
bob = User(id=2, username="bob")
NOTE = {"type": "friend_request", "data": {"from": "bob"}}


def test_anonymous_is_rejected() -> None:
    async def run() -> None:
        connected, _ = await open_tab(AnonymousUser()).connect()
        assert not connected

    asyncio.run(run())


def test_notification_reaches_only_the_recipient() -> None:
    async def run() -> None:
        ana_tab, bob_tab = open_tab(ana), open_tab(bob)
        await ana_tab.connect()
        await bob_tab.connect()

        await sync_to_async(notify_user)(ana.id, "friend_request", {"from": "bob"})

        assert await ana_tab.receive_json_from() == NOTE
        assert await bob_tab.receive_nothing()
        await ana_tab.disconnect()
        await bob_tab.disconnect()

    asyncio.run(run())


def test_notification_reaches_every_tab() -> None:
    async def run() -> None:
        tab_1, tab_2 = open_tab(ana), open_tab(ana)
        await tab_1.connect()
        await tab_2.connect()

        await sync_to_async(notify_user)(ana.id, "friend_request", {"from": "bob"})

        assert await tab_1.receive_json_from() == NOTE
        assert await tab_2.receive_json_from() == NOTE
        await tab_1.disconnect()
        await tab_2.disconnect()

    asyncio.run(run())


def test_reconnecting_subscribes_again() -> None:
    async def run() -> None:
        first = open_tab(ana)
        await first.connect()
        await first.disconnect()

        second = open_tab(ana)
        await second.connect()
        await sync_to_async(notify_user)(ana.id, "friend_request", {"from": "bob"})

        assert await second.receive_json_from() == NOTE
        await second.disconnect()

    asyncio.run(run())


def test_client_input_is_ignored() -> None:
    async def run() -> None:
        tab = open_tab(ana)
        await tab.connect()
        await tab.send_to(text_data="not json")
        await tab.send_to(bytes_data=b"\x00\x01")

        await sync_to_async(notify_user)(ana.id, "friend_request", {"from": "bob"})
        assert await tab.receive_json_from() == NOTE
        await tab.disconnect()

    asyncio.run(run())


def test_redis_down_does_not_raise(caplog: pytest.LogCaptureFixture) -> None:
    unreachable = {"hosts": ["redis://localhost:1/0"]}
    with override_settings(
        CHANNEL_LAYERS={
            "default": {"BACKEND": "channels_redis.core.RedisChannelLayer", "CONFIG": unreachable}
        }
    ):
        notify_user(ana.id, "friend_added", {"from": "bob"})

    assert "Could not notify user" in caplog.text


def test_dates_in_data_arrive_as_text() -> None:
    async def run() -> None:
        tab = open_tab(ana)
        await tab.connect()
        await sync_to_async(notify_user)(
            ana.id, "match_invite", {"at": datetime(2026, 12, 7, 10, 0)}
        )
        assert await tab.receive_json_from() == {
            "type": "match_invite",
            "data": {"at": "2026-12-07T10:00:00"},
        }
        await tab.disconnect()

    asyncio.run(run())


def make_friends() -> tuple[User, User]:
    a = User.objects.create_user(
        username="ana", email="ana@x.com", password="x", display_name="Ana"
    )
    b = User.objects.create_user(
        username="bob", email="bob@x.com", password="x", display_name="Bob"
    )
    Friendship.objects.create(user_1=a, user_2=b)
    return a, b


def test_friend_sees_online_and_offline() -> None:
    a, b = make_friends()

    async def run() -> None:
        bob_tab = open_tab(b)
        await bob_tab.connect()
        ana_tab = open_tab(a)
        await ana_tab.connect()
        assert await bob_tab.receive_json_from() == {
            "type": "presence",
            "data": {"user_id": a.id, "online": True},
        }
        await ana_tab.disconnect()
        assert await bob_tab.receive_json_from() == {
            "type": "presence",
            "data": {"user_id": a.id, "online": False},
        }
        await bob_tab.disconnect()

    asyncio.run(run())


def test_anotify_user_works_from_async_code() -> None:
    async def run() -> None:
        tab = open_tab(ana)
        await tab.connect()
        await anotify_user(ana.id, "friend_added", {"from": "bob"})
        assert await tab.receive_json_from() == {"type": "friend_added", "data": {"from": "bob"}}
        await tab.disconnect()

    asyncio.run(run())


def test_second_tab_and_closing_one_are_silent() -> None:
    a, b = make_friends()

    async def run() -> None:
        bob_tab = open_tab(b)
        await bob_tab.connect()
        tab_1, tab_2 = open_tab(a), open_tab(a)
        await tab_1.connect()
        await bob_tab.receive_json_from()
        await tab_2.connect()
        await tab_1.disconnect()
        assert await bob_tab.receive_nothing()
        await tab_2.disconnect()
        assert (await bob_tab.receive_json_from())["data"]["online"] is False
        await bob_tab.disconnect()

    asyncio.run(run())


def test_presence_has_ttl_and_heartbeat_refreshes_it(monkeypatch: pytest.MonkeyPatch) -> None:
    touched: list[tuple[str, int]] = []

    class SpyCache:
        def __getattr__(self, name: str) -> object:
            return getattr(cache, name)

        def touch(self, key: str, timeout: int) -> bool:
            touched.append((key, timeout))
            return cache.touch(key, timeout)

    monkeypatch.setattr(presence, "cache", SpyCache())
    assert presence.tab_opened(ana.id)
    presence.still_here(ana.id)
    assert touched == [(f"presence:{ana.id}", presence.PRESENCE_TTL)] * 2


def test_presence_survives_redis_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    class DownCache:
        def __getattr__(self, name: str) -> object:
            def down(*args: object, **kwargs: object) -> None:
                raise RedisError

            return down

    monkeypatch.setattr(presence, "cache", DownCache())
    assert presence.tab_opened(ana.id) is False
    assert presence.tab_closed(ana.id) is False
    presence.still_here(ana.id)
    assert presence.is_online(ana.id) is False
