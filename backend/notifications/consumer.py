import asyncio
from typing import Any

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from notifications.presence import HEARTBEAT_SECONDS, still_here, tab_closed, tab_opened
from notifications.service import anotify_user, user_group
from users.friends import friends_ids


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    user_id: int | None = None
    heartbeat: asyncio.Task[None] | None = None

    async def connect(self) -> None:
        user = self.scope["user"]
        if not user.is_authenticated:
            await self.close()
            return
        self.user_id = user.id
        await self.channel_layer.group_add(user_group(user.id), self.channel_name)
        await self.accept()
        if await database_sync_to_async(tab_opened)(user.id):
            await self.tell_friends(user.id, online=True)
        self.heartbeat = asyncio.create_task(self.keep_presence(user.id))

    async def receive(
        self,
        text_data: str | None = None,
        bytes_data: bytes | None = None,
        **kwargs: object,
    ) -> None:
        pass

    async def disconnect(self, code: int) -> None:
        if self.user_id is None:
            return
        if self.heartbeat is not None:
            self.heartbeat.cancel()
        await self.channel_layer.group_discard(user_group(self.user_id), self.channel_name)
        if await database_sync_to_async(tab_closed)(self.user_id):
            await self.tell_friends(self.user_id, online=False)

    async def keep_presence(self, user_id: int) -> None:
        while True:
            await asyncio.sleep(HEARTBEAT_SECONDS)
            await database_sync_to_async(still_here)(user_id)

    async def tell_friends(self, user_id: int, online: bool) -> None:
        for friend_id in await database_sync_to_async(friends_ids)(user_id):
            await anotify_user(friend_id, "presence", {"user_id": user_id, "online": online})

    async def notify(self, event: dict[str, Any]) -> None:
        await self.send_json({"type": event["kind"], "data": event["data"]})
