from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from core.health import check_database


@extend_schema(
    responses={
        200: inline_serializer(
            name="HealthSuccess",
            fields={
                "status": serializers.CharField(),
                "db": serializers.CharField(),
            },
        ),
        503: inline_serializer(
            name="HealthError",
            fields={
                "status": serializers.CharField(),
                "db": serializers.CharField(),
            },
        ),
    },
)
@api_view(["GET"])
@permission_classes([AllowAny])
def health(request: Request) -> Response:
    if check_database():
        return Response({"status": "ok", "db": "ok"})

    return Response({"status": "error", "db": "error"}, status=503)
