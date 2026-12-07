import logging

from django.core.cache import cache
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

PRESENCE_TTL = 60
HEARTBEAT_SECONDS = 20


def _key(user_id: int) -> str:
    return f"presence:{user_id}"


def tab_opened(user_id: int) -> bool:
    key = _key(user_id)
    try:
        cache.add(key, 0, timeout=PRESENCE_TTL)
        count = cache.incr(key)
        cache.touch(key, PRESENCE_TTL)
    except (RedisError, ValueError):
        logger.warning("Could not mark user %s online", user_id)
        return False
    return count == 1


def tab_closed(user_id: int) -> bool:
    try:
        return cache.decr(_key(user_id)) == 0
    except ValueError:
        return False
    except RedisError:
        logger.warning("Could not mark user %s offline", user_id)
        return False


def still_here(user_id: int) -> None:
    try:
        cache.touch(_key(user_id), PRESENCE_TTL)
    except RedisError:
        logger.warning("Could not refresh presence for user %s", user_id)


def is_online(user_id: int) -> bool:
    try:
        return bool(cache.get(_key(user_id), 0))
    except RedisError:
        return False
