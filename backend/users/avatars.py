from __future__ import annotations

from typing import Any

from django.core.files.uploadedfile import UploadedFile
from rest_framework import serializers

MAX_AVATAR_SIZE = 2 * 1024 * 1024
DEFAULT_AVATAR_URL = "/default-avatar.png"


def check_avatar(file: UploadedFile[Any]) -> str:
    if file.size is None or file.size > MAX_AVATAR_SIZE:
        raise serializers.ValidationError("The avatar must be 2 MB or smaller.")

    head = file.read(12)
    file.seek(0)

    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    raise serializers.ValidationError("The avatar must be a PNG, JPEG or WEBP image.")
