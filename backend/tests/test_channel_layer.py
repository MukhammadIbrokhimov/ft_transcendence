from typing import Any, cast

from channels_redis.core import RedisChannelLayer
from django.conf import settings


def test_redis_socket_timeout_outlasts_blocking_receive() -> None:
    config = cast(dict[str, Any], settings.CHANNEL_LAYERS["default"]["CONFIG"])
    (host,) = config["hosts"]
    assert host["socket_timeout"] > RedisChannelLayer(hosts=[host]).brpop_timeout
