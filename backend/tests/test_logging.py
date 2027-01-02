import os
import subprocess
import sys

import pytest

CRASHING_REQUEST = """
import logging
from unittest.mock import patch

import django

django.setup()

from django.test import Client

with patch("core.views.check_database", side_effect=RuntimeError("db probe crashed")):
    response = Client(raise_request_exception=False, HTTP_HOST="localhost").get("/api/health")
assert response.status_code == 500
logging.getLogger("game_server.room").error("game loop crashed")
"""


@pytest.mark.parametrize("debug", ["false", "true"])
def test_errors_reach_the_console_once(debug: str) -> None:
    # A fresh process, because pytest replaces the logging handlers in this one.
    result = subprocess.run(
        [sys.executable, "-c", CRASHING_REQUEST],
        env={**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings", "DJANGO_DEBUG": debug},
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stderr.count("RuntimeError: db probe crashed") == 1
    assert result.stderr.count("game loop crashed") == 1
