from __future__ import annotations

from typing import Any
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from notifications.presence import is_online
from users.avatars import DEFAULT_AVATAR_URL, check_avatar
from users.models import Match, MatchPlayer, Tournament, User


class UserSerializer(serializers.ModelSerializer[User]):
    avatar = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "email", "display_name", "avatar"]

    def get_avatar(self, user: User) -> str:
        if user.photo:
            return settings.MEDIA_URL + user.photo
        return DEFAULT_AVATAR_URL


class PublicUserSerializer(UserSerializer):
    class Meta(UserSerializer.Meta):
        fields = ["id", "username", "display_name", "avatar"]


class FriendSerializer(PublicUserSerializer):
    online = serializers.SerializerMethodField()

    class Meta(PublicUserSerializer.Meta):
        fields = [*PublicUserSerializer.Meta.fields, "online"]

    def get_online(self, user: User) -> bool:
        return is_online(user.pk)


class SignupSerializer(serializers.ModelSerializer[User]):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)
    display_name = serializers.CharField(max_length=150)

    class Meta:
        model = User
        fields = ["username", "email", "password", "display_name"]

    def validate_username(self, value: str) -> str:
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("A user with that username already exists.")
        return value

    def validate_email(self, value: str) -> str:
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with that email already exists.")
        return value

    def validate_display_name(self, value: str) -> str:
        if User.objects.filter(display_name__iexact=value).exists():
            raise serializers.ValidationError("A user with that display name already exists.")
        return value

    def validate_password(self, value: str) -> str:
        user = User(
            username=self.initial_data.get("username", ""),
            email=self.initial_data.get("email", ""),
        )
        try:
            password_validation.validate_password(value, user)
        except DjangoValidationError as e:
            raise serializers.ValidationError(list(e.messages)) from e
        return value

    def create(self, validated_data: dict[str, Any]) -> User:
        try:
            with transaction.atomic():
                return User.objects.create_user(**validated_data)
        except IntegrityError:
            errors: dict[str, str] = {}
            if User.objects.filter(username__iexact=validated_data["username"]).exists():
                errors["username"] = "A user with that username already exists."
            if User.objects.filter(email__iexact=validated_data["email"]).exists():
                errors["email"] = "A user with that email already exists."
            if User.objects.filter(display_name__iexact=validated_data["display_name"]).exists():
                errors["display_name"] = "A user with that display name already exists."
            raise serializers.ValidationError(errors) from None


class LoginSerializer(serializers.Serializer[Any]):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)


class ProfileUpdateSerializer(serializers.ModelSerializer[User]):
    display_name = serializers.CharField(max_length=150, required=False)
    avatar = serializers.FileField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ["display_name", "avatar"]

    def validate_display_name(self, value: str) -> str:
        taken = User.objects.filter(display_name__iexact=value)
        if self.instance is not None:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError("A user with that display name already exists.")
        return value

    def validate_avatar(self, value: UploadedFile[Any]) -> UploadedFile[Any]:
        extension = check_avatar(value)
        value.name = f"{uuid4().hex}.{extension}"
        return value

    def update(self, instance: User, validated_data: dict[str, Any]) -> User:
        avatar = validated_data.pop("avatar", None)
        old_photo = instance.photo
        if avatar is not None:
            instance.photo = default_storage.save(f"avatars/{avatar.name}", avatar)
        try:
            with transaction.atomic():
                user = super().update(instance, validated_data)
        except IntegrityError:
            if avatar is not None:
                default_storage.delete(instance.photo)
            raise serializers.ValidationError(
                {"display_name": "A user with that display name already exists."}
            ) from None
        if avatar is not None and old_photo:
            default_storage.delete(old_photo)
        return user


class MatchPlayerSerializer(serializers.ModelSerializer[MatchPlayer]):
    display_name = serializers.SerializerMethodField()

    class Meta:
        model = MatchPlayer
        fields = [
            "slot",
            "player_type",
            "user",
            "display_name",
            "guest_name",
            "score",
            "is_winner",
        ]

    def get_display_name(self, player: MatchPlayer) -> str:
        if player.player_type == MatchPlayer.PlayerType.AI:
            return "AI"

        if player.player_type == MatchPlayer.PlayerType.GUEST:
            return player.guest_name or "Guest"

        if player.user is not None:
            if not player.user.is_active:
                return "Anonymous Player"
            return player.user.display_name

        return "Unknown Player"


class MatchHistorySerializer(serializers.ModelSerializer[Match]):
    players = MatchPlayerSerializer(many=True, read_only=True)

    class Meta:
        model = Match
        fields = [
            "id",
            "play_mode",
            "game_mode",
            "status",
            "end_reason",
            "started_at",
            "finished_at",
            "players",
        ]


class UnlockedAchievementSerializer(serializers.Serializer[Any]):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    unlocked_at = serializers.DateTimeField(read_only=True)


class PlayerStatsSerializer(serializers.Serializer[Any]):
    wins = serializers.IntegerField(read_only=True)
    losses = serializers.IntegerField(read_only=True)
    win_rate = serializers.FloatField(
        read_only=True,
        help_text="Percent, 0-100",
    )
    rank = serializers.IntegerField(read_only=True, allow_null=True)
    level = serializers.IntegerField(read_only=True)
    achievements = UnlockedAchievementSerializer(many=True, read_only=True)


class LeaderboardSerializer(serializers.Serializer[Any]):
    user_id = serializers.IntegerField(read_only=True)
    display_name = serializers.CharField(read_only=True)
    wins = serializers.IntegerField(read_only=True)
    losses = serializers.IntegerField(read_only=True)
    win_rate = serializers.FloatField(
        read_only=True,
        help_text="Percent, 0-100",
    )
    rank = serializers.IntegerField(read_only=True)


class TournamentCreateSerializer(serializers.ModelSerializer[Tournament]):
    class Meta:
        model = Tournament
        fields = ["name", "number_of_players"]

    def validate_number_of_players(self, value: int) -> int:
        if value not in (4, 8):
            raise serializers.ValidationError("A tournament has 4 or 8 players.")
        return value


class TournamentSerializer(serializers.ModelSerializer[Tournament]):
    players = serializers.SerializerMethodField()

    class Meta:
        model = Tournament
        fields = ["id", "name", "state", "number_of_players", "players"]

    @extend_schema_field(PublicUserSerializer(many=True))
    def get_players(self, obj: Tournament) -> list[Any]:
        participants = obj.participants.select_related("user").order_by("registered_at", "id")
        return [PublicUserSerializer(p.user).data for p in participants]
