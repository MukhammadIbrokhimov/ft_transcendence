import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q

from users.models import User

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"
API_URL = "https://api.github.com"


class GitHubError(Exception):
    pass


@dataclass
class GitHubUser:
    id: int
    login: str
    email: str | None


def authorize_url(state: str) -> str:
    query = urlencode(
        {"client_id": settings.GITHUB_CLIENT_ID, "scope": "read:user user:email", "state": state}
    )
    return f"{AUTHORIZE_URL}?{query}"


def _call(url: str, data: dict[str, str] | None = None, token: str | None = None) -> Any:
    headers = {"Accept": "application/json"}
    if token:
        headers["authorization"] = f"Bearer {token}"
    body = urlencode(data).encode() if data is not None else None
    with urlopen(Request(url, data=body, headers=headers), timeout=5) as response:
        return json.load(response)


def exchange_code(code: str) -> str:
    answer = _call(
        TOKEN_URL,
        data={
            "client_id": settings.GITHUB_CLIENT_ID,
            "client_secret": settings.GITHUB_CLIENT_SECRET,
            "code": code,
        },
    )
    if "access_token" not in answer:
        raise GitHubError("github")
    return str(answer["access_token"])


def fetch_user(token: str) -> GitHubUser:
    profile = _call(f"{API_URL}/user", token=token)
    emails = _call(f"{API_URL}/user/emails", token=token)
    email = next((e["email"] for e in emails if e["primary"] and e["verified"]), None)
    return GitHubUser(id=profile["id"], login=profile["login"], email=email)


def user_for_github(gh: GitHubUser) -> User:
    user = User.objects.filter(github_id=gh.id).first()
    if user is not None:
        return user
    if gh.email is None:
        raise GitHubError("no_email")
    if User.objects.filter(email__iexact=gh.email).exists():
        raise GitHubError("email_taken")
    name = _free_name(gh.login)
    user = User(username=name, display_name=name, email=gh.email, github_id=gh.id)
    user.set_unusable_password()
    try:
        with transaction.atomic():
            user.save()
    except IntegrityError:
        return User.objects.get(github_id=gh.id)
    return user


def _free_name(login: str) -> str:
    name, n = login, 1
    while User.objects.filter(Q(username__iexact=name) | Q(display_name__iexact=name)).exists():
        n += 1
        name = f"{login}{n}"
    return name
