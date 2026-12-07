import json
import logging
from typing import Any

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.serializers.json import DjangoJSONEncoder
from redis.exceptions import RedisError

from notifications.consumer import user_group

logger = logging.getLogger(__name__)


async def anotify_user(user_id: int, kind: str, data: dict[str, Any]) -> None:
    channel_layer = get_channel_layer()
    data = json.loads(json.dumps(data, cls=DjangoJSONEncoder))
    try:
        await channel_layer.group_send(
            user_group(user_id),
            {"type": "notify", "kind": kind, "data": data},
        )
    except RedisError:
        logger.warning("Could not notify user %s (Redis unavailable)", user_id)


def notify_user(user_id: int, kind: str, data: dict[str, Any]) -> None:
    async_to_sync(anotify_user)(user_id, kind, data)
