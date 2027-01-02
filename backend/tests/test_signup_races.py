from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from pytest_django.fixtures import Settings
from rest_framework.exceptions import ValidationError

from users.models import User
from users.serializers import ProfileUpdateSerializer, SignupSerializer

GOOD_SIGNUP = {
    "username": "newuser",
    "email": "new@b.com",
    "password": "Str0ng-pass",
    "display_name": "NewUserthePixelNinja",
}

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["username", "email", "display_name"])
def test_signup_race_is_a_field_error(field: str) -> None:
    s = SignupSerializer(data=GOOD_SIGNUP)
    assert s.is_valid()

    taken = {"username": "zed", "email": "zed@b.com", "display_name": "Zed"}
    taken[field] = GOOD_SIGNUP[field].upper()
    User.objects.create_user(password="x", **taken)

    with pytest.raises(ValidationError) as e:
        s.save()
    assert field in e.value.detail


@pytest.mark.django_db
def test_username_is_unique_ignoring_case_in_db() -> None:
    User.objects.create_user(
        username="ana", email="ana@a.com", password="x", display_name="AnaTheNinja"
    )

    with pytest.raises(IntegrityError):
        User.objects.create_user(
            username="ana", email="secondana@a.com", password="z", display_name="AnaTheSecond"
        )


@pytest.mark.django_db
def test_profile_race_leaves_no_avatar_file(settings: Settings, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = tmp_path
    ana = User.objects.create_user(
        username="ana", email="ana@a.com", password="x", display_name="Ana"
    )
    s = ProfileUpdateSerializer(
        ana,
        data={"display_name": "bob", "avatar": SimpleUploadedFile("face.png", PNG)},
        partial=True,
    )
    assert s.is_valid()
    User.objects.create_user(username="bob", email="b@bob.com", password="c", display_name="bob")
    with pytest.raises(ValidationError) as e:
        s.save()
    assert "display_name" in e.value.detail
    assert list(tmp_path.rglob("*.png")) == []
