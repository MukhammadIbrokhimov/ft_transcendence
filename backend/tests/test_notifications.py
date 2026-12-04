import asyncio
from collections.abc import Iterator

import pytest
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import AnonymousUser
from django.test import override_settings

from notifications.consumer import NotificationConsumer
from notifications.service import notify_user
from users.models import User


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
