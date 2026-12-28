import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count, Q

from users.models import (
    FriendRequest,
    Friendship,
    Match,
    MatchPlayer,
    PlayerStats,
    User,
)

USERS = [
    # Pong creator
    {"username": "allan_alcorn", "display_name": "Allan Alcorn", "email": "allan@example.com"},
    # Football players
    {
        "username": "cristiano_ronaldo",
        "display_name": "Cristiano Ronaldo",
        "email": "ronaldo@example.com",
    },
    {"username": "kylian_mbappe", "display_name": "Kylian Mbappé", "email": "mbappe@example.com"},
    {
        "username": "erling_haaland",
        "display_name": "Erling Haaland",
        "email": "haaland@example.com",
    },
    {"username": "mohamed_salah", "display_name": "Mohamed Salah", "email": "salah@example.com"},
    # Team members
    {
        "username": "MukhammadIbrokhimov",
        "display_name": "Mukhammad",
        "email": "mukhammad@example.com",
    },
    {"username": "WaPoco", "display_name": "WaPoco", "email": "wapoco@example.com"},
    {"username": "Gmasfisch", "display_name": "Gmasfisch", "email": "gmasfisch@example.com"},
    {"username": "ca-atcode", "display_name": "ca-atcode", "email": "ca-atcode@example.com"},
    {"username": "habibma", "display_name": "habibma", "email": "habibma@example.com"},
]

SEED_TIME = datetime(2026, 11, 15, 12, tzinfo=UTC)


class Command(BaseCommand):
    help = "Seed the database with development data (10 users, friendships, and matches)."

    def handle(self, *args: object, **options: object) -> None:
        if not settings.DEBUG:
            raise CommandError("Seeding is only allowed when DEBUG=True.")

        with transaction.atomic():
            users = self._create_users()
            self._create_friendships(users)
            self._create_friend_requests(users)
            self._create_local_matches(users)
            self._create_online_matches(users)
            self._sync_player_stats()

        self.stdout.write(self.style.SUCCESS("Seeding complete."))

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    def _create_users(self) -> list[User]:
        users = []

        for data in USERS:
            user = User.objects.filter(username=data["username"]).first()

            if user is None:
                password = secrets.token_urlsafe(16)
                user = User.objects.create_user(**data, password=password)
                self.stdout.write(f"  created user: {user.username} (password: {password})")

            elif user.email.lower() != data["email"] or user.display_name != data["display_name"]:
                raise CommandError(f"Conflicting existing user: {user.username}")

            users.append(user)

        return users

    def _create_friendships(self, users: list[User]) -> None:
        # pairs: (0,1), (0,2), (1,2), (3,4), (5,6), (7,8), (8,9)
        pairs = [(0, 1), (0, 2), (1, 2), (3, 4), (5, 6), (7, 8), (8, 9)]
        for i, j in pairs:
            u1, u2 = sorted([users[i], users[j]], key=lambda u: u.pk)
            Friendship.objects.get_or_create(user_1=u1, user_2=u2)
        self.stdout.write(f"  ensured {len(pairs)} friendships")

    def _create_friend_requests(self, users: list[User]) -> None:
        # Pending requests between users who are not yet friends.
        requests = [(2, 3), (4, 6), (7, 9)]

        for s_idx, r_idx in requests:
            sender, receiver = users[s_idx], users[r_idx]

            # Check if they are already friends.
            u1, u2 = sorted([sender, receiver], key=lambda u: u.pk)
            if Friendship.objects.filter(user_1=u1, user_2=u2).exists():
                continue

            request = FriendRequest.objects.filter(
                Q(sender=sender, receiver=receiver) | Q(sender=receiver, receiver=sender)
            ).first()

            if request is None:
                FriendRequest.objects.create(sender=sender, receiver=receiver)
            elif request.sender_id != sender.pk:
                raise CommandError("Existing friend request has the opposite direction")

        self.stdout.write(f"  ensured up to {len(requests)} friend requests")

    def _ensure_match(
        self,
        *,
        started_at: datetime,
        match_defaults: dict[str, Any],
        participants: list[dict[str, Any]],
    ) -> None:
        match, created = Match.objects.get_or_create(
            started_at=started_at,
            tournament=None,
            defaults=match_defaults,
        )

        if not created and any(
            getattr(match, field) != value for field, value in match_defaults.items()
        ):
            raise CommandError("Conflicting existing match")

        for participant in participants:
            slot = participant["slot"]
            defaults = {key: value for key, value in participant.items() if key != "slot"}

            match_player, created = MatchPlayer.objects.get_or_create(
                match=match,
                slot=slot,
                defaults=defaults,
            )

            if not created and any(
                getattr(match_player, field) != value for field, value in defaults.items()
            ):
                raise CommandError("Conflicting existing match player")

    def _create_local_matches(self, users: list[User]) -> None:
        now = SEED_TIME

        # 4 finished local multiplayer matches (User vs User)
        scenarios = [
            (users[0], users[1], 7, 3),
            (users[2], users[3], 5, 7),
            (users[4], users[5], 7, 0),
            (users[6], users[7], 4, 7),
        ]

        for idx, (p1, p2, s1, s2) in enumerate(scenarios):
            started = now - timedelta(days=idx + 1, hours=2)
            finished = started + timedelta(minutes=15)
            winner = p1 if s1 > s2 else p2

            participants: list[dict[str, Any]] = [
                {
                    "slot": slot,
                    "user": player,
                    "player_type": MatchPlayer.PlayerType.USER,
                    "score": score,
                    "is_winner": player == winner,
                }
                for slot, player, score in [(1, p1, s1), (2, p2, s2)]
            ]

            self._ensure_match(
                started_at=started,
                match_defaults={
                    "play_mode": Match.PlayMode.LOCAL,
                    "game_mode": Match.GameMode.MULTIPLAYER,
                    "status": Match.Status.FINISHED,
                    "end_reason": Match.EndReason.SCORE,
                    "finished_at": finished,
                },
                participants=participants,
            )

        # (game_mode, player1, player2_type, guest_name, scores)
        extra_scenarios = [
            (Match.GameMode.SINGLE_PLAYER, users[0], MatchPlayer.PlayerType.AI, None, 7, 4),
            (
                Match.GameMode.MULTIPLAYER,
                users[2],
                MatchPlayer.PlayerType.GUEST,
                "Local Challenger",
                7,
                3,
            ),
            (Match.GameMode.SINGLE_PLAYER, None, MatchPlayer.PlayerType.AI, "Guest Player", 3, 7),
        ]

        for idx, (game_mode, first_player, opponent_type, guest_name, s1, s2) in enumerate(
            extra_scenarios
        ):
            started = now - timedelta(days=idx + 5, hours=2)
            finished = started + timedelta(minutes=15)

            participants = [
                {
                    "slot": 1,
                    "user": first_player,
                    "player_type": (
                        MatchPlayer.PlayerType.USER
                        if first_player is not None
                        else MatchPlayer.PlayerType.GUEST
                    ),
                    "guest_name": guest_name if first_player is None else None,
                    "score": s1,
                    "is_winner": s1 > s2,
                },
                {
                    "slot": 2,
                    "user": None,
                    "player_type": opponent_type,
                    "guest_name": guest_name
                    if opponent_type == MatchPlayer.PlayerType.GUEST
                    else None,
                    "score": s2,
                    "is_winner": s2 > s1,
                },
            ]

            self._ensure_match(
                started_at=started,
                match_defaults={
                    "play_mode": Match.PlayMode.LOCAL,
                    "game_mode": game_mode,
                    "status": Match.Status.FINISHED,
                    "end_reason": Match.EndReason.SCORE,
                    "finished_at": finished,
                },
                participants=participants,
            )

        self.stdout.write("  ensured 7 finished local matches")

    def _create_online_matches(self, users: list[User]) -> None:
        base_time = SEED_TIME

        # 3 finished online multiplayer matches
        scenarios = [
            (users[0], users[3], 7, 5),
            (users[1], users[4], 2, 7),
            (users[8], users[9], 7, 6),
        ]

        for idx, (p1, p2, s1, s2) in enumerate(scenarios):
            started = base_time - timedelta(hours=idx * 3 + 1)
            finished = started + timedelta(minutes=15)
            winner = p1 if s1 > s2 else p2

            participants = [
                {
                    "slot": slot,
                    "user": player,
                    "player_type": MatchPlayer.PlayerType.USER,
                    "score": score,
                    "is_winner": player == winner,
                }
                for slot, player, score in [(1, p1, s1), (2, p2, s2)]
            ]

            self._ensure_match(
                started_at=started,
                match_defaults={
                    "play_mode": Match.PlayMode.ONLINE,
                    "game_mode": Match.GameMode.MULTIPLAYER,
                    "status": Match.Status.FINISHED,
                    "end_reason": Match.EndReason.SCORE,
                    "finished_at": finished,
                },
                participants=participants,
            )

        # 1 in-progress online multiplayer match
        participants = [
            {
                "slot": slot,
                "user": player,
                "player_type": MatchPlayer.PlayerType.USER,
            }
            for slot, player in [(1, users[5]), (2, users[6])]
        ]

        self._ensure_match(
            started_at=base_time - timedelta(minutes=5),
            match_defaults={
                "play_mode": Match.PlayMode.ONLINE,
                "game_mode": Match.GameMode.MULTIPLAYER,
                "status": Match.Status.IN_PROGRESS,
            },
            participants=participants,
        )

        self.stdout.write("  ensured 3 finished + 1 in-progress online matches")

    def _sync_player_stats(self) -> None:
        stats = (
            MatchPlayer.objects.filter(
                match__status=Match.Status.FINISHED,
                match__play_mode=Match.PlayMode.ONLINE,
                user_id__isnull=False,
            )
            .values("user_id")
            .annotate(
                wins=Count("id", filter=Q(is_winner=True)),
                losses=Count("id", filter=Q(is_winner=False)),
            )
        )

        for row in stats:
            PlayerStats.objects.update_or_create(
                user_id=row["user_id"],
                defaults={
                    "wins": row["wins"],
                    "losses": row["losses"],
                },
            )
