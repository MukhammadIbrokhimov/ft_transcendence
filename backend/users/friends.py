from django.db.models import Q

from users.models import Friendship, User


def ordered_pair(a: User, b: User) -> tuple[User, User]:
    if a.pk < b.pk:
        return a, b
    return b, a


def friends_ids(user_id: int) -> list[int]:
    pairs = Friendship.objects.filter(Q(user_1_id=user_id) | Q(user_2_id=user_id)).values_list(
        "user_1_id", "user_2_id"
    )
    return [b if a == user_id else a for a, b in pairs]
