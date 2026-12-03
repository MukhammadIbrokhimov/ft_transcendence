from typing import Any

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from notifications.consumer import user_group


def notify_user(user_id: int, kind: str, data: dict[str, Any]) -> None:
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        user_group(user_id),
        {"type": "notify", "kind": kind, "data": data},
    )
