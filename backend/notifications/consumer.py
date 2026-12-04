from typing import Any

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from notifications.presence import tab_closed, tab_opened
from users.friends import friends_ids


def user_group(user_id: int) -> str:
    return f"user_{user_id}"


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    user_id: int | None = None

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
        await self.channel_layer.group_discard(user_group(self.user_id), self.channel_name)
        if await database_sync_to_async(tab_closed)(self.user_id):
            await self.tell_friends(self.user_id, online=False)

    async def tell_friends(self, user_id: int, online: bool) -> None:
        for friend_id in await database_sync_to_async(friends_ids)(user_id):
            await self.channel_layer.group_send(
                user_group(friend_id),
                {
                    "type": "notify",
                    "kind": "presence",
                    "data": {"user_id": user_id, "online": online},
                },
            )

    async def notify(self, event: dict[str, Any]) -> None:
        await self.send_json({"type": event["kind"], "data": event["data"]})
