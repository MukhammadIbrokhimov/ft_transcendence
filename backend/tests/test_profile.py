from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from pytest_django.fixtures import Settings
from rest_framework.test import APIClient

from users.avatars import MAX_AVATAR_SIZE
from users.models import User

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20


@pytest.fixture(autouse=True)
def media(settings: Settings, tmp_path: Path) -> Path:
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def ana(db: None) -> User:
    return User.objects.create_user(
        username="ana", email="ana@b.com", password="secret123", display_name="AnathePongQueen"
    )


@pytest.fixture
def api(ana: User) -> APIClient:
    client = APIClient()
    client.force_login(ana)
    return client


def upload(content: bytes, name: str = "face.png") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, content, content_type="image/png")


def test_profile_requires_login(db: None) -> None:
    r = APIClient().patch("/api/users/me", {"display_name": "New"}, format="json")
    assert r.status_code == 403


def test_change_display_name(api: APIClient, ana: User) -> None:
    r = api.patch("/api/users/me", {"display_name": "NewName"}, format="json")
    assert r.status_code == 200
    assert r.json()["display_name"] == "NewName"
    ana.refresh_from_db()
    assert ana.display_name == "NewName"


def test_default_avatar_when_none_set(api: APIClient) -> None:
    r = api.patch("/api/users/me", {}, format="json")
    assert r.status_code == 200
    assert r.json()["avatar"] == "/default-avatar.png"


def test_upload_png_avatar(api: APIClient, ana: User, media: Path) -> None:
    r = api.patch("/api/users/me", {"avatar": upload(PNG)}, format="multipart")
    assert r.status_code == 200
    ana.refresh_from_db()
    assert ana.photo.startswith("avatars/")
    assert ana.photo.endswith(".png")
    assert r.json()["avatar"] == "/media/" + ana.photo
    assert (media / ana.photo).read_bytes() == PNG


def test_avatar_too_big(api: APIClient, ana: User) -> None:
    too_big = PNG + b"\x00" * (MAX_AVATAR_SIZE - len(PNG) + 1)
    r = api.patch("/api/users/me", {"avatar": upload(too_big)}, format="multipart")
    assert r.status_code == 400
    assert "avatar" in r.json()
    ana.refresh_from_db()
    assert ana.photo == ""


def test_avatar_fake_type_rejected(api: APIClient, ana: User) -> None:
    fake = b"MZ\x90\x00 this is really an exe"
    r = api.patch("/api/users/me", {"avatar": upload(fake, "face.png")}, format="multipart")
    assert r.status_code == 400
    assert "avatar" in r.json()
    ana.refresh_from_db()
    assert ana.photo == ""


@pytest.mark.parametrize(
    ("content", "extension"),
    [
        (b"\xff\xd8\xff\xe0" + b"\x00" * 20, ".jpg"),
        (b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 20, ".webp"),
    ],
)
def test_jpeg_and_webp_accepted(api: APIClient, ana: User, content: bytes, extension: str) -> None:
    r = api.patch("/api/users/me", {"avatar": upload(content, "x.png")}, format="multipart")
    assert r.status_code == 200
    ana.refresh_from_db()
    assert ana.photo.endswith(extension)


def test_new_avatar_deletes_old_one(api: APIClient, ana: User, media: Path) -> None:
    api.patch("/api/users/me", {"avatar": upload(PNG)}, format="multipart")
    ana.refresh_from_db()
    old = ana.photo

    api.patch("/api/users/me", {"avatar": upload(PNG)}, format="multipart")
    ana.refresh_from_db()
    assert ana.photo != old
    assert not (media / old).exists()
    assert (media / ana.photo).exists()


def test_display_name_taken(api: APIClient, ana: User) -> None:
    User.objects.create_user(
        username="bob", email="bob@b.com", password="secret123", display_name="BobBlocker"
    )
    r = api.patch("/api/users/me", {"display_name": "bobblocker"}, format="json")
    assert r.status_code == 400
    assert "display_name" in r.json()


def test_keeping_own_display_name_is_ok(api: APIClient) -> None:
    r = api.patch("/api/users/me", {"display_name": "AnathePongQueen"}, format="json")
    assert r.status_code == 200


@pytest.mark.parametrize("name", ["", "  "])
def test_blank_display_name_rejected(api: APIClient, ana: User, name: str) -> None:
    r = api.patch("/api/users/me", {"display_name": name}, format="json")
    assert r.status_code == 400
    assert "display_name" in r.json()
    ana.refresh_from_db()
    assert ana.display_name == "AnathePongQueen"
