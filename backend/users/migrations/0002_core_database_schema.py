import django.db.models.deletion
import django.db.models.functions.comparison
import django.db.models.functions.text
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def backfill_emails(apps, schema_editor):
    User = apps.get_model("users", "User")
    db_alias = schema_editor.connection.alias
    for user in User.objects.using(db_alias).filter(email="").iterator():
        user.email = f"user_{user.pk}@example.invalid"
        user.save(update_fields=["email"])


def backfill_display_names(apps, schema_editor):
    User = apps.get_model("users", "User")
    db_alias = schema_editor.connection.alias
    for user in User.objects.using(db_alias).filter(display_name="").iterator():
        user.display_name = f"player_{user.pk}"
        user.save(update_fields=["display_name"])


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0001_initial"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="user",
            options={},
        ),
        # --- User fields ---
        migrations.AddField(
            model_name="user",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="user",
            name="display_name",
            field=models.CharField(blank=True, max_length=150, default=""),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="user",
            name="photo",
            field=models.CharField(
                blank=True, default="profile_photos/default.png", max_length=255
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        # --- Backfill blank emails before making unique ---
        migrations.RunPython(backfill_emails, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="email",
            field=models.EmailField(max_length=254, unique=True),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("email"),
                name="unique_user_email_ci",
            ),
        ),
        # --- Backfill blank display names before making unique ---
        migrations.RunPython(backfill_display_names, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="display_name",
            field=models.CharField(max_length=150),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("display_name"),
                name="unique_user_display_name_ci",
            ),
        ),
        # --- Tournament ---
        migrations.CreateModel(
            name="Tournament",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("name", models.CharField(max_length=150)),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("open_registration", "Open Registration"),
                            ("closed_registration", "Closed Registration"),
                            ("started", "Started"),
                            ("finished", "Finished"),
                            ("cancelled", "Cancelled"),
                        ],
                        default="open_registration",
                        max_length=20,
                    ),
                ),
                ("number_of_players", models.PositiveIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "winner_user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="won_tournaments",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="tournament",
            constraint=models.CheckConstraint(
                condition=models.Q(("number_of_players__gte", 4)),
                name="tournament_min_four_players",
            ),
        ),
        migrations.AddConstraint(
            model_name="tournament",
            constraint=models.CheckConstraint(
                condition=models.Q(("number_of_players__in", [4, 8, 16, 32, 64, 128])),
                name="tournament_power_of_two",
            ),
        ),
        migrations.AddConstraint(
            model_name="tournament",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "state__in",
                        [
                            "open_registration",
                            "closed_registration",
                            "started",
                            "finished",
                            "cancelled",
                        ],
                    )
                ),
                name="tournament_valid_state",
            ),
        ),
        migrations.AddConstraint(
            model_name="tournament",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("state", "finished"), ("winner_user__isnull", False)),
                    models.Q(
                        models.Q(("state", "finished"), _negated=True),
                        ("winner_user__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="tournament_winner_iff_finished",
            ),
        ),
        # --- Match ---
        migrations.CreateModel(
            name="Match",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "play_mode",
                    models.CharField(
                        choices=[("local", "Local"), ("online", "Online")], max_length=10
                    ),
                ),
                (
                    "game_mode",
                    models.CharField(
                        choices=[
                            ("single_player", "Single Player"),
                            ("multiplayer", "Multiplayer"),
                        ],
                        max_length=20,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending"),
                            ("in_progress", "In Progress"),
                            ("finished", "Finished"),
                            ("cancelled", "Cancelled"),
                        ],
                        default="pending",
                        max_length=20,
                    ),
                ),
                (
                    "end_reason",
                    models.CharField(
                        blank=True,
                        choices=[("score", "Score"), ("forfeit", "Forfeit")],
                        max_length=10,
                        null=True,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("round_number", models.PositiveIntegerField(blank=True, null=True)),
                (
                    "next_match",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="previous_matches",
                        to="users.match",
                    ),
                ),
                (
                    "tournament",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="matches",
                        to="users.tournament",
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(("play_mode__in", ["local", "online"])),
                name="match_valid_play_mode",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(("game_mode__in", ["single_player", "multiplayer"])),
                name="match_valid_game_mode",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status__in", ["pending", "in_progress", "finished", "cancelled"])
                ),
                name="match_valid_status",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("end_reason__isnull", True),
                    ("end_reason__in", ["score", "forfeit"]),
                    _connector="OR",
                ),
                name="match_valid_end_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("play_mode", "local"), ("game_mode", "multiplayer"), _connector="OR"
                ),
                name="match_online_multiplayer_only",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("end_reason__isnull", False), ("status", "finished")),
                    models.Q(
                        models.Q(("status", "finished"), _negated=True),
                        ("end_reason__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="match_finished_requires_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("next_match__isnull", True),
                    models.Q(("next_match_id", models.F("id")), _negated=True),
                    _connector="OR",
                ),
                name="match_no_self_progression",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("round_number__isnull", True), ("round_number__gt", 0), _connector="OR"
                ),
                name="match_positive_round",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("finished_at__isnull", True), ("started_at__isnull", False), _connector="OR"
                ),
                name="match_start_before_finish",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("finished_at__isnull", True),
                    ("finished_at__gte", models.F("started_at")),
                    _connector="OR",
                ),
                name="match_valid_time_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "in_progress"), _negated=True),
                    ("started_at__isnull", False),
                    _connector="OR",
                ),
                name="match_in_progress_requires_started_at",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "finished"), _negated=True),
                    ("started_at__isnull", False),
                    _connector="OR",
                ),
                name="match_finished_requires_started_at",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "finished"), _negated=True),
                    ("finished_at__isnull", False),
                    _connector="OR",
                ),
                name="match_finished_requires_finished_at",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("round_number__isnull", True),
                    ("tournament__isnull", False),
                    _connector="OR",
                ),
                name="match_round_requires_tournament",
            ),
        ),
        migrations.AddConstraint(
            model_name="match",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("next_match__isnull", True),
                    ("tournament__isnull", False),
                    _connector="OR",
                ),
                name="match_next_match_requires_tournament",
            ),
        ),
        # --- MatchPlayer ---
        migrations.CreateModel(
            name="MatchPlayer",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "player_type",
                    models.CharField(
                        choices=[("user", "User"), ("guest", "Guest"), ("ai", "AI")], max_length=10
                    ),
                ),
                ("guest_name", models.CharField(blank=True, max_length=150, null=True)),
                ("slot", models.PositiveSmallIntegerField()),
                ("score", models.PositiveIntegerField(default=0)),
                ("is_winner", models.BooleanField(default=False)),
                (
                    "match",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="players",
                        to="users.match",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="match_participations",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("match", "user"), name="unique_match_user"),
                    models.UniqueConstraint(fields=("match", "slot"), name="unique_match_slot"),
                    models.CheckConstraint(
                        condition=models.Q(("player_type__in", ["user", "guest", "ai"])),
                        name="match_player_valid_type",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("slot__in", [1, 2])),
                        name="match_player_valid_slot",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("guest_name__isnull", True),
                                ("player_type", "user"),
                                ("user__isnull", False),
                            ),
                            models.Q(
                                ("guest_name__isnull", False),
                                ("player_type", "guest"),
                                ("user__isnull", True),
                            ),
                            models.Q(
                                ("guest_name__isnull", True),
                                ("player_type", "ai"),
                                ("user__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="match_player_valid_identity",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("player_type", "ai")),
                        fields=("match",),
                        name="unique_ai_per_match",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("is_winner", True)),
                        fields=("match",),
                        name="unique_winner_per_match",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("score__gte", 0)),
                        name="match_player_nonnegative_score",
                    ),
                ],
            },
        ),
        # --- Friendship ---
        migrations.CreateModel(
            name="Friendship",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user_1",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="friendships_as_user_1",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "user_2",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="friendships_as_user_2",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("user_1", "user_2"), name="unique_friendship_pair"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("user_1_id__lt", models.F("user_2_id"))),
                        name="friendship_ordered_users",
                    ),
                ],
            },
        ),
        # --- FriendRequest ---
        migrations.CreateModel(
            name="FriendRequest",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "receiver",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="received_friend_requests",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "sender",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="sent_friend_requests",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("sender", models.F("receiver")), _negated=True),
                        name="friend_request_no_self",
                    ),
                    models.UniqueConstraint(
                        django.db.models.functions.comparison.Least("sender_id", "receiver_id"),
                        django.db.models.functions.comparison.Greatest("sender_id", "receiver_id"),
                        name="unique_pending_friend_request_pair",
                    ),
                ],
            },
        ),
        # --- TournamentParticipant ---
        migrations.CreateModel(
            name="TournamentParticipant",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("registered_at", models.DateTimeField(auto_now_add=True)),
                (
                    "tournament",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="participants",
                        to="users.tournament",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="tournament_registrations",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="tournamentparticipant",
            constraint=models.UniqueConstraint(
                fields=("tournament", "user"), name="unique_tournament_participant"
            ),
        ),
    ]
