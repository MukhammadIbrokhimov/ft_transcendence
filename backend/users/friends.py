from users.models import User


def ordered_pair(a: User, b: User) -> tuple[User, User]:
    if a.pk < b.pk:
        return a, b
    return b, a
