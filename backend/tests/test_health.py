import pytest
from django.db import OperationalError, connections
from django.test import Client


def test_health_ok(client: Client, db: None) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok"}


def test_health_db_down(client: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("core.views.check_database", lambda: False)
    r = client.get("/api/health")
    assert r.status_code == 503
    assert r.json() == {"status": "error", "db": "error"}


def test_check_database_false_on_operational_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from core.health import check_database

    def boom(self: object) -> None:
        raise OperationalError("connection refused")

    monkeypatch.setattr(type(connections["default"]), "cursor", boom)
    assert check_database() is False
