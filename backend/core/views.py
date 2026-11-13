from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from core.health import check_database


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request: Request) -> Response:
    if check_database():
        return Response({"status": "ok", "db": "ok"})
    return Response({"status": "error", "db": "error"}, status=503)
