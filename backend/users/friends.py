from django.db import IntegrityError, transaction
from django.db.models import Q

from users.models import FriendRequest, Friendship, User


def ordered_pair(a: User, b: User) -> tuple[User, User]:
    if a.pk < b.pk:
        return a, b
    return b, a


def friends_ids(user_id: int) -> list[int]:
    pairs = Friendship.objects.filter(Q(user_1_id=user_id) | Q(user_2_id=user_id)).values_list(
        "user_1_id", "user_2_id"
    )
    return [b if a == user_id else a for a, b in pairs]


def are_friends(a: User, b: User) -> bool:
    user_1, user_2 = ordered_pair(a, b)
    return Friendship.objects.filter(user_1=user_1, user_2=user_2).exists()


@transaction.atomic
def accept_request(sender: User, receiver: User) -> None:
    FriendRequest.objects.filter(sender=sender, receiver=receiver).delete()
    user_1, user_2 = ordered_pair(sender, receiver)
    Friendship.objects.get_or_create(user_1=user_1, user_2=user_2)


def add_friend(sender: User, receiver: User) -> tuple[str, bool]:
    if are_friends(sender, receiver):
        return "friends", False
    if FriendRequest.objects.filter(sender=receiver, receiver=sender).exists():
        accept_request(receiver, sender)
        return "friends", True
    if FriendRequest.objects.filter(sender=sender, receiver=receiver).exists():
        return "pending", False
    try:
        with transaction.atomic():
            FriendRequest.objects.create(sender=sender, receiver=receiver)
    except IntegrityError:
        return add_friend(sender, receiver)
    return "pending", True
