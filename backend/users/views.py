from django.contrib.auth import authenticate, login, logout
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from users.models import Match, MatchPlayer, User
from users.serializers import (
    LoginSerializer,
    MatchHistorySerializer,
    ProfileUpdateSerializer,
    SignupSerializer,
    UserSerializer,
)


def enforce_csrf(request: Request) -> None:
    SessionAuthentication().enforce_csrf(request)


@api_view(["GET"])
def me(request: Request) -> Response:
    assert isinstance(request.user, User)
    return Response(UserSerializer(request.user).data)


@api_view(["GET"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf(request: Request) -> Response:
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
@permission_classes([AllowAny])
def signup(request: Request) -> Response:
    enforce_csrf(request)
    serializer = SignupSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()
    login(request, user, backend="users.backends.EmailBackend")
    return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request: Request) -> Response:
    enforce_csrf(request)
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = authenticate(
        request,
        email=serializer.validated_data["email"],
        password=serializer.validated_data["password"],
    )
    if user is None:
        return Response(
            {"detail": "Invalid email or password"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    login(request, user)
    return Response(UserSerializer(user).data)


@api_view(["POST"])
def logout_view(request: Request) -> Response:
    logout(request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["PATCH"])
def update_profile(request: Request) -> Response:
    assert isinstance(request.user, User)
    serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(UserSerializer(request.user).data)


@api_view(["GET"])
def match_history(request: Request, user_id: int) -> Response:
    get_object_or_404(User, pk=user_id)

    matches = (
        Match.objects.filter(players__user_id=user_id)
        .prefetch_related(
            Prefetch(
                "players",
                queryset=MatchPlayer.objects.select_related("user").order_by("slot"),
            )
        )
        .order_by("-started_at", "-id")
    )

    paginator = PageNumberPagination()
    paginator.page_size = 10

    page = paginator.paginate_queryset(matches, request)
    serializer = MatchHistorySerializer(page, many=True)

    return paginator.get_paginated_response(serializer.data)
