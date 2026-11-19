from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from users.models import User
from users.serializers import UserSerializer


@api_view(["GET"])
def me(request: Request) -> Response:
    assert isinstance(request.user, User)
    return Response(UserSerializer(request.user).data)
