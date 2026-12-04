from django.core.cache import cache


def _key(user_id: int) -> str:
    return f"presence:{user_id}"


def tab_opened(user_id: int) -> bool:
    key = _key(user_id)
    cache.add(key, 0, timeout=None)
    return cache.incr(key) == 1


def tab_closed(user_id: int) -> bool:
    try:
        return cache.decr(_key(user_id)) == 0
    except ValueError:
        return False


def is_online(user_id: int) -> bool:
    return bool(cache.get(_key(user_id), 0))
