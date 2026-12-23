from math import hypot

import pytest

from game_engine.engine import GameEngine
from game_engine.settings import DEFAULT_SETTINGS, GameSettings, parse_game_settings


def test_default_settings_apply_without_choices() -> None:
    settings = parse_game_settings({})

    assert settings == DEFAULT_SETTINGS == GameSettings()
    assert GameEngine().get_state()["settings"] == {
        "width": 800,
        "height": 600,
        "ball_speed": 5.0,
        "ball_radius": 10,
        "paddle_width": 15,
        "paddle_height": 100,
        "paddle_speed": 5,
        "paddle_inset": 10,
        "power_ups": False,
        "map": "classic",
    }


@pytest.mark.parametrize(
    ("choices", "expected"),
    [
        ({"ball_speed": 7}, GameSettings(ball_speed=7.0)),
        ({"paddle_height": 90}, GameSettings(paddle_height=90)),
        ({"power_ups": True}, GameSettings(power_ups=True)),
        ({"map": "wide"}, GameSettings(width=960, height=480, map="wide")),
    ],
)
def test_partial_settings_apply_defaults_to_omitted_fields(
    choices: object, expected: GameSettings
) -> None:
    assert parse_game_settings(choices) == expected


@pytest.mark.parametrize(("ball_speed", "paddle_height"), [(2, 50), (10, 200)])
def test_settings_accept_inclusive_numeric_limits(ball_speed: int, paddle_height: int) -> None:
    settings = parse_game_settings({"ball_speed": ball_speed, "paddle_height": paddle_height})

    assert settings.ball_speed == ball_speed
    assert type(settings.ball_speed) is float
    assert settings.paddle_height == paddle_height


@pytest.mark.parametrize("choices", [None, [], "classic", 0, False, {"width": 960}, {"typo": 7}])
def test_reject_invalid_settings_object(choices: object) -> None:
    with pytest.raises(ValueError):
        parse_game_settings(choices)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ball_speed", True),
        ("ball_speed", None),
        ("ball_speed", "5"),
        ("ball_speed", 1.99),
        ("ball_speed", 10.01),
        ("ball_speed", float("nan")),
        ("ball_speed", float("inf")),
        ("ball_speed", -float("inf")),
        ("ball_speed", 10**100),
        ("paddle_height", False),
        ("paddle_height", None),
        ("paddle_height", "100"),
        ("paddle_height", 100.0),
        ("paddle_height", 49),
        ("paddle_height", 201),
        ("power_ups", 1),
        ("power_ups", "true"),
        ("power_ups", None),
        ("map", None),
        ("map", "unknown"),
        ("map", ["classic"]),
        ("map", {"name": "wide"}),
    ],
)
def test_reject_invalid_setting_values(field: str, value: object) -> None:
    with pytest.raises(ValueError):
        parse_game_settings({field: value})


def test_custom_settings_control_engine_and_state() -> None:
    settings = parse_game_settings(
        {"ball_speed": 8.5, "paddle_height": 80, "power_ups": True, "map": "wide"}
    )
    engine = GameEngine(settings)

    assert engine.settings is settings
    assert (engine.width, engine.height) == (960, 480)
    assert (engine.ball.x, engine.ball.y) == (480, 240)
    assert hypot(engine.ball.vx, engine.ball.vy) == pytest.approx(8.5)
    for paddle in (engine.left_paddle, engine.right_paddle):
        assert paddle.height == 80
        assert paddle.y == 200
    assert engine.get_state()["settings"] == settings.to_state()

    # A client snapshot is independent of the authoritative settings.
    snapshot = engine.get_state()
    snapshot["settings"]["power_ups"] = False
    assert engine.settings.power_ups is True
    assert engine.get_state()["settings"]["power_ups"] is True

    engine.ball.x = engine.width + engine.ball.radius + 1
    engine.ball.vx = 0
    engine.ball.vy = 0
    engine.update()

    assert engine.score.left == 1
    assert (engine.ball.x, engine.ball.y) == (480, 240)
    assert hypot(engine.ball.vx, engine.ball.vy) == pytest.approx(8.5)
    assert engine.get_state()["settings"] == settings.to_state()
    assert GameEngine().settings == DEFAULT_SETTINGS
