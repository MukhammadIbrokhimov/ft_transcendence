import secrets

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.db.models import Prefetch, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
    inline_serializer,
)
from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view, permission_classes
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from notifications.service import notify_user
from users import github
from users.achievements import calculate_level
from users.friends import accept_request, add_friend, ordered_pair
from users.models import (
    FriendRequest,
    Friendship,
    Match,
    MatchPlayer,
    PlayerStats,
    Tournament,
    User,
    UserAchievement,
)
from users.ranking import get_player_rank, ranked_player_stats
from users.serializers import (
    FriendSerializer,
    LeaderboardSerializer,
    LoginSerializer,
    MatchHistorySerializer,
    PlayerStatsSerializer,
    ProfileUpdateSerializer,
    PublicUserSerializer,
    SignupSerializer,
    TournamentCreateSerializer,
    TournamentSerializer,
    UserSerializer,
)
from users.tournaments import join_tournament, start_tournament


def enforce_csrf(request: Request) -> None:
    SessionAuthentication().enforce_csrf(request)


@extend_schema(responses={200: UserSerializer, 204: None})
@api_view(["GET"])
@permission_classes([AllowAny])
def me(request: Request) -> Response:
    if not request.user.is_authenticated:
        return Response(status=status.HTTP_204_NO_CONTENT)
    assert isinstance(request.user, User)
    return Response(UserSerializer(request.user).data)


@extend_schema(responses={204: None})
@api_view(["GET"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf(request: Request) -> Response:
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=SignupSerializer, responses={201: UserSerializer})
@api_view(["POST"])
@permission_classes([AllowAny])
def signup(request: Request) -> Response:
    enforce_csrf(request)
    serializer = SignupSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()
    login(request, user, backend="users.backends.EmailBackend")
    return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@extend_schema(request=LoginSerializer, responses={200: UserSerializer})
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


GITHUB_STATE = "github_oauth_state"
LOGIN_ERROR_URL = "/login?github_error="


@require_GET
def github_login(request: HttpRequest) -> HttpResponse:
    if not settings.GITHUB_CLIENT_ID:
        return redirect(LOGIN_ERROR_URL + "disabled")
    state = secrets.token_urlsafe(32)
    request.session[GITHUB_STATE] = state
    return redirect(github.authorize_url(state))


@require_GET
def github_callback(request: HttpRequest) -> HttpResponse:
    expected = request.session.pop(GITHUB_STATE, None)
    state = request.GET.get("state", "")
    code = request.GET.get("code", "")
    github_error = request.GET.get("error", "")
    if github_error == "access_denied":
        return redirect(LOGIN_ERROR_URL + "access_denied")
    if expected is None or not secrets.compare_digest(state, expected) or not code:
        return redirect(LOGIN_ERROR_URL + "state")
    try:
        user = github.user_for_github(github.fetch_user(github.exchange_code(code)))
    except github.GitHubError as error:
        return redirect(f"{LOGIN_ERROR_URL}{error}")
    except (OSError, ValueError, KeyError):
        return redirect(LOGIN_ERROR_URL + "github")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("/profile")


@extend_schema(request=None, responses={204: None})
@api_view(["POST"])
def logout_view(request: Request) -> Response:
    logout(request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=ProfileUpdateSerializer, responses={200: UserSerializer})
@api_view(["PATCH"])
def update_profile(request: Request) -> Response:
    assert isinstance(request.user, User)
    serializer = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(UserSerializer(request.user).data)


@extend_schema(
    parameters=[
        OpenApiParameter(
            name="page",
            type=int,
            location=OpenApiParameter.QUERY,
            required=False,
        ),
    ],
    responses={
        200: inline_serializer(
            name="PaginatedMatchHistory",
            fields={
                "count": serializers.IntegerField(),
                "next": serializers.URLField(allow_null=True),
                "previous": serializers.URLField(allow_null=True),
                "results": MatchHistorySerializer(many=True),
            },
        ),
    },
)
@api_view(["GET"])
def match_history(request: Request, user_id: int) -> Response:
    get_object_or_404(User, pk=user_id)

    matches = (
        Match.objects.filter(
            players__user_id=user_id,
            status=Match.Status.FINISHED,
        )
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


FRIEND_STATUS = inline_serializer(
    name="FriendStatus",
    fields={"status": serializers.ChoiceField(choices=["pending", "friends"])},
)


@extend_schema_view(
    post=extend_schema(
        request=None,
        responses={200: FRIEND_STATUS, 201: FRIEND_STATUS},
    ),
    delete=extend_schema(
        request=None,
        responses={204: None},
    ),
)
@api_view(["POST", "DELETE"])
def friend_view(request: Request, user_id: int) -> Response:
    assert isinstance(request.user, User)
    other = get_object_or_404(User, pk=user_id)
    if other == request.user:
        return Response(
            {"detail": "You can't be friends with yourself."}, status=status.HTTP_400_BAD_REQUEST
        )
    user_1, user_2 = ordered_pair(request.user, other)

    if request.method == "DELETE":
        Friendship.objects.filter(user_1=user_1, user_2=user_2).delete()
        FriendRequest.objects.filter(sender=request.user, receiver=other).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    state, changed = add_friend(request.user, other)
    if changed:
        kind = "friend_request" if state == "pending" else "friend_accepted"
        notify_user(other.pk, kind, {"from": PublicUserSerializer(request.user).data})
    return Response(
        {"status": state},
        status=status.HTTP_201_CREATED if changed else status.HTTP_200_OK,
    )


@extend_schema(responses={200: FriendSerializer(many=True)})
@api_view(["GET"])
def friend_list_view(request: Request) -> Response:
    assert isinstance(request.user, User)
    me = request.user
    friendships = Friendship.objects.filter(Q(user_1=me) | Q(user_2=me)).select_related(
        "user_1", "user_2"
    )
    friends = [f.user_2 if f.user_1_id == me.pk else f.user_1 for f in friendships]
    return Response(FriendSerializer(friends, many=True).data)


@extend_schema(
    responses={
        200: inline_serializer(
            name="FriendRequests",
            fields={
                "received": PublicUserSerializer(many=True),
                "sent": PublicUserSerializer(many=True),
            },
        )
    }
)
@api_view(["GET"])
def friend_requests_view(request: Request) -> Response:
    assert isinstance(request.user, User)
    received = [r.sender for r in FriendRequest.objects.filter(receiver=request.user)]
    sent = [r.receiver for r in FriendRequest.objects.filter(sender=request.user)]
    return Response(
        {
            "received": PublicUserSerializer(received, many=True).data,
            "sent": PublicUserSerializer(sent, many=True).data,
        }
    )


@extend_schema(request=None, responses={201: FRIEND_STATUS})
@api_view(["POST"])
def friend_request_accept(request: Request, user_id: int) -> Response:
    assert isinstance(request.user, User)
    friend_request = get_object_or_404(FriendRequest, sender_id=user_id, receiver=request.user)
    accept_request(friend_request.sender, request.user)
    notify_user(user_id, "friend_accepted", {"from": PublicUserSerializer(request.user).data})
    return Response(
        {"status": "friends"},
        status=status.HTTP_201_CREATED,
    )


@extend_schema(request=None, responses={204: None})
@api_view(["POST"])
def friend_request_decline(request: Request, user_id: int) -> Response:
    assert isinstance(request.user, User)
    FriendRequest.objects.filter(sender_id=user_id, receiver=request.user).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(responses={200: PlayerStatsSerializer})
@api_view(["GET"])
def user_stats(request: Request, user_id: int) -> Response:
    """Return a user's online match statistics, level, and achievements."""
    get_object_or_404(User, pk=user_id)

    stats = PlayerStats.objects.filter(user_id=user_id).first()

    wins = stats.wins if stats else 0
    losses = stats.losses if stats else 0

    total = wins + losses
    win_rate = round(wins / total * 100, 2) if total else 0.0
    rank = get_player_rank(user_id, wins, losses)

    achievements = [
        {
            "code": unlock.achievement.code,
            "name": unlock.achievement.name,
            "description": unlock.achievement.description,
            "unlocked_at": unlock.unlocked_at,
        }
        for unlock in UserAchievement.objects.filter(user_id=user_id)
        .select_related("achievement")
        .order_by("unlocked_at", "pk")
    ]

    data = {
        "wins": wins,
        "losses": losses,
        "win_rate": win_rate,
        "rank": rank,
        "level": calculate_level(wins),
        "achievements": achievements,
    }

    return Response(PlayerStatsSerializer(data).data)


@extend_schema(
    parameters=[
        OpenApiParameter(
            name="page",
            type=int,
            location=OpenApiParameter.QUERY,
            required=False,
        ),
    ],
    responses={
        200: inline_serializer(
            name="PaginatedLeaderboard",
            fields={
                "count": serializers.IntegerField(),
                "next": serializers.URLField(allow_null=True),
                "previous": serializers.URLField(allow_null=True),
                "results": LeaderboardSerializer(many=True),
            },
        ),
    },
)
@api_view(["GET"])
def leaderboard(request: Request) -> Response:
    players = ranked_player_stats().select_related("user")

    paginator = PageNumberPagination()
    paginator.page_size = 10

    page = paginator.paginate_queryset(players, request)
    assert page is not None
    assert paginator.page is not None

    results = []
    for position, stats in enumerate(page, start=paginator.page.start_index()):
        total = stats.wins + stats.losses

        results.append(
            {
                "user_id": stats.user_id,
                "display_name": stats.user.display_name,
                "wins": stats.wins,
                "losses": stats.losses,
                "win_rate": round(stats.wins / total * 100, 2),
                "rank": position,
            }
        )

    return paginator.get_paginated_response(LeaderboardSerializer(results, many=True).data)


@extend_schema_view(
    get=extend_schema(responses={200: TournamentSerializer(many=True)}),
    post=extend_schema(request=TournamentCreateSerializer, responses={201: TournamentSerializer}),
)
@api_view(["GET", "POST"])
def tournament_list_create(request: Request) -> Response:
    assert isinstance(request.user, User)
    if request.method == "GET":
        tournaments = Tournament.objects.filter(state=Tournament.State.OPEN_REGISTRATION).order_by(
            "-created_at"
        )
        return Response(TournamentSerializer(tournaments, many=True).data)
    serializer = TournamentCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    with transaction.atomic():
        tournament = serializer.save()
        join_tournament(tournament, request.user)
    return Response(TournamentSerializer(tournament).data, status=status.HTTP_201_CREATED)


@extend_schema(responses={200: TournamentSerializer})
@api_view(["GET"])
def tournament_detail(request: Request, tournament_id: int) -> Response:
    tournament = get_object_or_404(Tournament, pk=tournament_id)
    return Response(TournamentSerializer(tournament).data)


@extend_schema(request=None, responses={200: TournamentSerializer})
@api_view(["POST"])
def tournament_join(request: Request, tournament_id: int) -> Response:
    assert isinstance(request.user, User)
    tournament = get_object_or_404(Tournament, pk=tournament_id)
    try:
        join_tournament(tournament, request.user)
    except ValueError as error:
        return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
    tournament.refresh_from_db()
    return Response(TournamentSerializer(tournament).data)


@extend_schema(request=None, responses={200: TournamentSerializer})
@api_view(["POST"])
def tournament_start(request: Request, tournament_id: int) -> Response:
    assert isinstance(request.user, User)
    tournament = get_object_or_404(Tournament, pk=tournament_id)
    creator = tournament.participants.order_by("registered_at", "id").first()
    if creator is None or request.user != creator.user:
        return Response(
            {"detail": "Tournament can only be started by its creator"},
            status=status.HTTP_403_FORBIDDEN,
        )
    try:
        start_tournament(tournament)
    except ValueError as error:
        return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
    tournament.refresh_from_db()
    return Response(TournamentSerializer(tournament).data)
