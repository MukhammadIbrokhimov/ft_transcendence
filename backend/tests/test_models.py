from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.utils import timezone

from users.models import (
    FriendRequest,
    Friendship,
    Match,
    MatchPlayer,
    Tournament,
    TournamentParticipant,
    User,
)


def make_user(username: str, email: str, display_name: str) -> User:
    return User.objects.create_user(
        username=username,
        email=email,
        password="secret123",
        display_name=display_name,
    )


def make_match(play_mode: str = "local", game_mode: str = "multiplayer") -> Match:
    return Match.objects.create(play_mode=play_mode, game_mode=game_mode)


# ==================== User ====================


def test_signup_two_users_different_display_names(db: None) -> None:
    make_user("ana", "ana@b.com", "Ana")
    make_user("bob", "bob@b.com", "Bob")
    assert User.objects.count() == 2


def test_duplicate_display_name_rejected(db: None) -> None:
    make_user("ana", "ana@b.com", "PongMaster")
    with pytest.raises(IntegrityError):
        make_user("bob", "bob@b.com", "PongMaster")


def test_display_name_case_insensitive_unique(db: None) -> None:
    make_user("ana", "ana@b.com", "pongmaster")
    with pytest.raises(IntegrityError):
        make_user("bob", "bob@b.com", "PONGMASTER")


def test_duplicate_email_rejected(db: None) -> None:
    make_user("ana", "ana@b.com", "Ana")
    with pytest.raises(IntegrityError):
        make_user("bob", "ana@b.com", "Bob")


def test_email_case_insensitive_unique(db: None) -> None:
    make_user("ana", "ana@b.com", "Ana")
    with pytest.raises(IntegrityError):
        make_user("bob", "ANA@B.COM", "Bob")


# ==================== Friendship ====================


def test_duplicate_friendship_rejected(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")
    u2 = make_user("bob", "bob@b.com", "Bob")
    Friendship.objects.create(user_1=u1, user_2=u2)
    with pytest.raises(IntegrityError):
        Friendship.objects.create(user_1=u1, user_2=u2)


def test_friendship_self_reference_rejected(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")
    with pytest.raises(IntegrityError):
        Friendship.objects.create(user_1=u1, user_2=u1)


def test_friendship_wrong_order_rejected(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")
    u2 = make_user("bob", "bob@b.com", "Bob")
    with pytest.raises(IntegrityError):
        Friendship.objects.create(user_1=u2, user_2=u1)


# ==================== FriendRequest ====================


def test_friend_request_self_rejected(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")
    with pytest.raises(IntegrityError):
        FriendRequest.objects.create(sender=u1, receiver=u1)


def test_duplicate_friend_request_rejected(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")
    u2 = make_user("bob", "bob@b.com", "Bob")
    FriendRequest.objects.create(sender=u1, receiver=u2)
    with pytest.raises(IntegrityError):
        FriendRequest.objects.create(sender=u1, receiver=u2)


def test_reversed_friend_request_rejected(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")
    u2 = make_user("bob", "bob@b.com", "Bob")
    FriendRequest.objects.create(sender=u1, receiver=u2)
    with pytest.raises(IntegrityError):
        FriendRequest.objects.create(sender=u2, receiver=u1)


# ==================== MatchPlayer / slot ====================


def test_match_player_slot_unique_per_match(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")
    u2 = make_user("bob", "bob@b.com", "Bob")
    m = make_match()
    MatchPlayer.objects.create(match=m, user=u1, player_type="user", slot=1)
    with pytest.raises(IntegrityError):
        MatchPlayer.objects.create(match=m, user=u2, player_type="user", slot=1)


def test_match_player_slot_invalid_value_rejected(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")
    m = make_match()
    with pytest.raises(IntegrityError):
        MatchPlayer.objects.create(match=m, user=u1, player_type="user", slot=3)


def test_match_player_two_slots_accepted(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")
    u2 = make_user("bob", "bob@b.com", "Bob")
    m = make_match()
    MatchPlayer.objects.create(match=m, user=u1, player_type="user", slot=1)
    MatchPlayer.objects.create(match=m, user=u2, player_type="user", slot=2)
    assert m.players.count() == 2


# ==================== MatchPlayer winner ====================


def test_match_cannot_have_two_winners(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "AnathePongQueen")
    u2 = make_user("bob", "bob@b.com", "BobthePaddleKing")
    match = make_match()

    MatchPlayer.objects.create(
        match=match,
        user=u1,
        player_type="user",
        slot=1,
        is_winner=True,
    )

    with pytest.raises(IntegrityError):
        MatchPlayer.objects.create(
            match=match,
            user=u2,
            player_type="user",
            slot=2,
            is_winner=True,
        )


# ==================== MatchPlayer identity ====================


def test_user_player_requires_user(db: None) -> None:
    match = make_match()

    with pytest.raises(IntegrityError):
        MatchPlayer.objects.create(
            match=match,
            player_type="user",
            slot=1,
        )


def test_guest_player_requires_guest_name(db: None) -> None:
    match = make_match()

    with pytest.raises(IntegrityError):
        MatchPlayer.objects.create(
            match=match,
            player_type="guest",
            slot=1,
        )


def test_ai_player_cannot_reference_user(db: None) -> None:
    user = make_user("ana", "ana@b.com", "AnathePongQueen")
    match = make_match()

    with pytest.raises(IntegrityError):
        MatchPlayer.objects.create(
            match=match,
            user=user,
            player_type="ai",
            slot=1,
        )


# ==================== Match status/timestamp coupling ====================


def test_finished_match_requires_finished_at(db: None) -> None:
    m = make_match()

    with pytest.raises(IntegrityError):
        Match.objects.filter(pk=m.pk).update(
            status="finished",
            end_reason="score",
            started_at=timezone.now(),
        )


def test_finished_match_requires_started_at(db: None) -> None:
    m = make_match()

    with pytest.raises(IntegrityError):
        Match.objects.filter(pk=m.pk).update(
            status="finished",
            end_reason="score",
            finished_at=timezone.now(),
        )


def test_in_progress_match_requires_started_at(db: None) -> None:
    m = make_match()

    with pytest.raises(IntegrityError):
        Match.objects.filter(pk=m.pk).update(
            status="in_progress",
        )


def test_match_cannot_finish_before_start(db: None) -> None:
    match = make_match()
    started_at = timezone.now()

    with pytest.raises(IntegrityError):
        Match.objects.filter(pk=match.pk).update(
            started_at=started_at,
            finished_at=started_at - timedelta(minutes=5),
        )


# ==================== Match bracket fields require tournament ====================


def test_round_number_without_tournament_rejected(db: None) -> None:
    with pytest.raises(IntegrityError):
        Match.objects.create(
            play_mode="local",
            game_mode="multiplayer",
            round_number=1,
        )


def test_next_match_without_tournament_rejected(db: None) -> None:
    m1 = make_match()
    m2 = make_match()

    with pytest.raises(IntegrityError):
        Match.objects.filter(pk=m1.pk).update(next_match=m2)


# ==================== Tournament winner iff finished ====================


def test_open_tournament_cannot_have_winner(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")

    with pytest.raises(IntegrityError):
        Tournament.objects.create(
            name="T1",
            state="open_registration",
            number_of_players=4,
            winner_user=u1,
        )


def test_finished_tournament_requires_winner(db: None) -> None:
    with pytest.raises(IntegrityError):
        Tournament.objects.create(
            name="T1",
            state="finished",
            number_of_players=4,
        )


def test_finished_tournament_with_winner_accepted(db: None) -> None:
    u1 = make_user("ana", "ana@b.com", "Ana")

    t = Tournament.objects.create(
        name="T1",
        state="finished",
        number_of_players=4,
        winner_user=u1,
    )

    assert t.pk is not None


# ==================== TournamentParticipant ====================


def test_duplicate_tournament_participant_rejected(db: None) -> None:
    user = make_user("ana", "ana@b.com", "AnathePongQueen")

    tournament = Tournament.objects.create(
        name="Pong Championship",
        number_of_players=4,
    )

    TournamentParticipant.objects.create(
        tournament=tournament,
        user=user,
    )

    with pytest.raises(IntegrityError):
        TournamentParticipant.objects.create(
            tournament=tournament,
            user=user,
        )
