import pytest
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_openapi_schema() -> None:
    client = APIClient()

    response = client.get(
        reverse("schema"),
        HTTP_ACCEPT="application/json",
    )

    assert response.status_code == 200

    schema = response.json()

    assert schema["openapi"].startswith("3.")
    assert "/api/health" in schema["paths"]
    assert "/api/auth/login" in schema["paths"]
    assert "/api/users/{user_id}/matches" in schema["paths"]
