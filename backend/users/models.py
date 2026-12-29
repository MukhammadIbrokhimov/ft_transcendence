from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import F, Q, UniqueConstraint
from django.db.models.functions import Lower

# ==================== User Model ====================


class User(AbstractUser):
    """Custom user model for the Pong application."""

    REQUIRED_FIELDS = ["email", "display_name"]

    # make sure the email is unique
    email = models.EmailField(unique=True)

    display_name = models.CharField(max_length=150)

    # Store the profile picture path; image handling is managed by the backend.
    photo = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )
    # Set for users who signed up or logged in with GitHub (their GitHub account id).
    github_id = models.BigIntegerField(unique=True, null=True, blank=True)

    # tracks accounts creation and updates
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            UniqueConstraint(
                Lower("email"),
                name="unique_user_email_ci",
            ),
            UniqueConstraint(
                Lower("display_name"),
                name="unique_user_display_name_ci",
            ),
            UniqueConstraint(
                Lower("username"),
                name="unique_user_username_ci",
            ),
        ]


# ==================== Friendship Model ====================


class Friendship(models.Model):
    """Represents an accepted friendship between two users."""

    # Both fields reference the custom User model.
    user_1 = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="friendships_as_user_1",
    )

    user_2 = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="friendships_as_user_2",
    )

    # Timestamp when the friendship was created.
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # Prevent duplicate friendships.
            models.UniqueConstraint(
                fields=["user_1", "user_2"],
                name="unique_friendship_pair",
            ),
            # Enforce ordering and prevent self-friendships.
            models.CheckConstraint(
                condition=Q(user_1_id__lt=F("user_2_id")),
                name="friendship_ordered_users",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_1_id} ↔ {self.user_2_id}"


# ==================== FriendRequest Model ====================


class FriendRequest(models.Model):
    """Represents a pending friendship request between two users."""

    # User sending the request.
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_friend_requests",
    )

    # User receiving the request.
    receiver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_friend_requests",
    )

    # Timestamp when the request was created.
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # Prevent users from sending requests to themselves.
            models.CheckConstraint(
                condition=~models.Q(sender=models.F("receiver")),
                name="friend_request_no_self",
            ),
            # Prevent duplicate requests in either direction.
            models.UniqueConstraint(
                models.functions.Least("sender_id", "receiver_id"),
                models.functions.Greatest("sender_id", "receiver_id"),
                name="unique_pending_friend_request_pair",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.sender_id} → {self.receiver_id}"


# ==================== Match Model ====================


class Match(models.Model):
    """Represents a local or online Pong match."""

    class PlayMode(models.TextChoices):
        LOCAL = "local", "Local"
        ONLINE = "online", "Online"

    class GameMode(models.TextChoices):
        SINGLE_PLAYER = "single_player", "Single Player"
        MULTIPLAYER = "multiplayer", "Multiplayer"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_PROGRESS = "in_progress", "In Progress"
        FINISHED = "finished", "Finished"
        CANCELLED = "cancelled", "Cancelled"

    class EndReason(models.TextChoices):
        SCORE = "score", "Score"
        FORFEIT = "forfeit", "Forfeit"

    # Match configuration.
    play_mode = models.CharField(
        max_length=10,
        choices=PlayMode.choices,
    )
    game_mode = models.CharField(
        max_length=20,
        choices=GameMode.choices,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    end_reason = models.CharField(  # noqa: DJ001
        max_length=10,
        choices=EndReason.choices,
        null=True,
        blank=True,
    )

    # Match timestamps.
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    # Optional tournament and bracket information.
    tournament = models.ForeignKey(
        "Tournament",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="matches",
    )
    round_number = models.PositiveIntegerField(
        null=True,
        blank=True,
    )
    next_match = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="previous_matches",
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(play_mode__in=["local", "online"]),
                name="match_valid_play_mode",
            ),
            models.CheckConstraint(
                condition=Q(game_mode__in=["single_player", "multiplayer"]),
                name="match_valid_game_mode",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "pending",
                        "in_progress",
                        "finished",
                        "cancelled",
                    ]
                ),
                name="match_valid_status",
            ),
            models.CheckConstraint(
                condition=Q(end_reason__isnull=True) | Q(end_reason__in=["score", "forfeit"]),
                name="match_valid_end_reason",
            ),
            models.CheckConstraint(
                condition=Q(play_mode="local") | Q(game_mode="multiplayer"),
                name="match_online_multiplayer_only",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="finished", end_reason__isnull=False)
                    | (~Q(status="finished") & Q(end_reason__isnull=True))
                ),
                name="match_finished_requires_reason",
            ),
            models.CheckConstraint(
                condition=Q(next_match__isnull=True) | ~Q(next_match_id=F("id")),
                name="match_no_self_progression",
            ),
            models.CheckConstraint(
                condition=Q(round_number__isnull=True) | Q(round_number__gt=0),
                name="match_positive_round",
            ),
            models.CheckConstraint(
                condition=Q(finished_at__isnull=True) | Q(started_at__isnull=False),
                name="match_start_before_finish",
            ),
            models.CheckConstraint(
                condition=Q(finished_at__isnull=True) | Q(finished_at__gte=F("started_at")),
                name="match_valid_time_range",
            ),
            # in_progress requires started_at.
            models.CheckConstraint(
                condition=~Q(status="in_progress") | Q(started_at__isnull=False),
                name="match_in_progress_requires_started_at",
            ),
            # finished requires both started_at and finished_at.
            models.CheckConstraint(
                condition=~Q(status="finished") | Q(started_at__isnull=False),
                name="match_finished_requires_started_at",
            ),
            models.CheckConstraint(
                condition=~Q(status="finished") | Q(finished_at__isnull=False),
                name="match_finished_requires_finished_at",
            ),
            # round_number and next_match require tournament.
            models.CheckConstraint(
                condition=Q(round_number__isnull=True) | Q(tournament__isnull=False),
                name="match_round_requires_tournament",
            ),
            models.CheckConstraint(
                condition=Q(next_match__isnull=True) | Q(tournament__isnull=False),
                name="match_next_match_requires_tournament",
            ),
        ]

    def __str__(self) -> str:
        return f"Match {self.pk} ({self.status})"


# ==================== MatchPlayer Model ====================


class MatchPlayer(models.Model):
    """Represents a participant in a Pong match."""

    class PlayerType(models.TextChoices):
        USER = "user", "User"
        GUEST = "guest", "Guest"
        AI = "ai", "AI"

    # Match this participant belongs to.
    match = models.ForeignKey(
        Match,
        on_delete=models.CASCADE,
        related_name="players",
    )

    # Registered user, or NULL for guests and AI.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="match_participations",
    )

    # Participant identity.
    player_type = models.CharField(
        max_length=10,
        choices=PlayerType.choices,
    )
    guest_name = models.CharField(  # noqa: DJ001
        max_length=150,
        null=True,
        blank=True,
    )

    # Side in the match (1 = left, 2 = right).
    slot = models.PositiveSmallIntegerField()

    # Participant result.
    score = models.PositiveIntegerField(default=0)
    is_winner = models.BooleanField(default=False)

    class Meta:
        constraints = [
            # A registered user cannot appear twice in one match.
            models.UniqueConstraint(
                fields=["match", "user"],
                name="unique_match_user",
            ),
            # Each slot can only be taken once per match.
            models.UniqueConstraint(
                fields=["match", "slot"],
                name="unique_match_slot",
            ),
            # Slot must be 1 or 2.
            models.CheckConstraint(
                condition=Q(slot__in=[1, 2]),
                name="match_player_valid_slot",
            ),
            # Restrict participant types.
            models.CheckConstraint(
                condition=Q(player_type__in=["user", "guest", "ai"]),
                name="match_player_valid_type",
            ),
            # Ensure identity fields match the participant type.
            models.CheckConstraint(
                condition=(
                    Q(
                        player_type="user",
                        user__isnull=False,
                        guest_name__isnull=True,
                    )
                    | Q(
                        player_type="guest",
                        user__isnull=True,
                        guest_name__isnull=False,
                    )
                    | Q(
                        player_type="ai",
                        user__isnull=True,
                        guest_name__isnull=True,
                    )
                ),
                name="match_player_valid_identity",
            ),
            # Only one AI opponent per match.
            models.UniqueConstraint(
                fields=["match"],
                condition=Q(player_type="ai"),
                name="unique_ai_per_match",
            ),
            # At most one winner per match.
            models.UniqueConstraint(
                fields=["match"],
                condition=Q(is_winner=True),
                name="unique_winner_per_match",
            ),
            # Scores cannot be negative.
            models.CheckConstraint(
                condition=Q(score__gte=0),
                name="match_player_nonnegative_score",
            ),
        ]

    def __str__(self) -> str:
        return f"Match {self.match_id} - {self.player_type}"


# ==================== Tournament Model ====================


class Tournament(models.Model):
    """Represents a single-elimination Pong tournament."""

    class State(models.TextChoices):
        OPEN_REGISTRATION = "open_registration", "Open Registration"
        CLOSED_REGISTRATION = "closed_registration", "Closed Registration"
        STARTED = "started", "Started"
        FINISHED = "finished", "Finished"
        CANCELLED = "cancelled", "Cancelled"

    # Tournament information.
    name = models.CharField(max_length=150)

    state = models.CharField(
        max_length=20,
        choices=State.choices,
        default=State.OPEN_REGISTRATION,
    )

    # Number of participants required for the tournament.
    number_of_players = models.PositiveIntegerField()

    # Registered user who won the tournament.
    winner_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="won_tournaments",
    )

    # Track tournament creation and updates.
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # Require at least four players.
            models.CheckConstraint(
                condition=Q(number_of_players__gte=4),
                name="tournament_min_four_players",
            ),
            # Require a power-of-two player count.
            models.CheckConstraint(
                condition=Q(number_of_players__in=[4, 8, 16, 32, 64, 128]),
                name="tournament_power_of_two",
            ),
            # Restrict tournament states.
            models.CheckConstraint(
                condition=Q(
                    state__in=[
                        "open_registration",
                        "closed_registration",
                        "started",
                        "finished",
                        "cancelled",
                    ]
                ),
                name="tournament_valid_state",
            ),
            # winner is set if and only if state is finished.
            models.CheckConstraint(
                condition=(
                    Q(state="finished", winner_user__isnull=False)
                    | (~Q(state="finished") & Q(winner_user__isnull=True))
                ),
                name="tournament_winner_iff_finished",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.state})"


# ==================== TournamentParticipant Model ====================


class TournamentParticipant(models.Model):
    """Represents a user's registration in a tournament."""

    # Tournament the user registered for.
    tournament = models.ForeignKey(
        Tournament,
        on_delete=models.PROTECT,
        related_name="participants",
    )

    # Registered participant.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="tournament_registrations",
    )

    # Timestamp when the user registered.
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # Prevent duplicate registrations in the same tournament.
            models.UniqueConstraint(
                fields=["tournament", "user"],
                name="unique_tournament_participant",
            ),
        ]

    def __str__(self) -> str:
        return f"Tournament {self.tournament_id} - User {self.user_id}"


# ==================== PlayerStats Model ====================


class PlayerStats(models.Model):
    """Track wins and losses for a registered player."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="stats",
    )
    wins = models.PositiveIntegerField(default=0)
    losses = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"Stats for user {self.user_id}"


# ==================== Achievement Model ====================


class Achievement(models.Model):
    """Define an achievement players can unlock."""

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=255)

    def __str__(self) -> str:
        return self.name


# ==================== UserAchievement Model ====================


class UserAchievement(models.Model):
    """Track achievements unlocked by a player."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="achievement_unlocks",
    )

    achievement = models.ForeignKey(
        Achievement,
        on_delete=models.PROTECT,
        related_name="unlocks",
    )

    unlocked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "achievement"],
                name="unique_user_achievement",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id}: {self.achievement.code}"
