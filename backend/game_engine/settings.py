from dataclasses import dataclass
from typing import Literal, TypedDict

GameMap = Literal["classic", "wide"]


class GameSettingsPayload(TypedDict, total=False):
    ball_speed: float
    paddle_height: int
    power_ups: bool
    map: GameMap


class SettingsState(TypedDict):
    width: int
    height: int
    ball_speed: float
    ball_radius: int
    paddle_width: int
    paddle_height: int
    paddle_speed: int
    paddle_inset: int
    power_ups: bool
    map: GameMap


@dataclass(frozen=True)
class GameSettings:
    width: int = 800
    height: int = 600
    ball_speed: float = 5.0
    ball_radius: int = 10
    paddle_width: int = 15
    paddle_height: int = 100
    paddle_speed: int = 5
    paddle_inset: int = 10
    power_ups: bool = False
    map: GameMap = "classic"

    def to_state(self) -> SettingsState:
        return {
            "width": self.width,
            "height": self.height,
            "ball_speed": self.ball_speed,
            "ball_radius": self.ball_radius,
            "paddle_width": self.paddle_width,
            "paddle_height": self.paddle_height,
            "paddle_speed": self.paddle_speed,
            "paddle_inset": self.paddle_inset,
            "power_ups": self.power_ups,
            "map": self.map,
        }


DEFAULT_SETTINGS = GameSettings()

_MAP_DIMENSIONS: dict[GameMap, tuple[int, int]] = {
    "classic": (DEFAULT_SETTINGS.width, DEFAULT_SETTINGS.height),
    "wide": (960, 480),
}


def parse_game_settings(payload: object) -> GameSettings:
    """Validate client customization choices and fill in server-controlled defaults."""
    if not isinstance(payload, dict):
        raise ValueError("Settings must be an object")

    if payload.keys() - GameSettingsPayload.__annotations__.keys():
        raise ValueError("Unknown game setting")

    ball_speed = payload.get("ball_speed", DEFAULT_SETTINGS.ball_speed)
    if (type(ball_speed) is not int and type(ball_speed) is not float) or not (
        2 <= ball_speed <= 10
    ):
        raise ValueError("Ball speed must be a number between 2 and 10")

    paddle_height = payload.get("paddle_height", DEFAULT_SETTINGS.paddle_height)
    if type(paddle_height) is not int or not 50 <= paddle_height <= 200:
        raise ValueError("Paddle height must be an integer between 50 and 200")

    power_ups = payload.get("power_ups", DEFAULT_SETTINGS.power_ups)
    if type(power_ups) is not bool:
        raise ValueError("Power-ups must be a boolean")

    selected_map = payload.get("map", DEFAULT_SETTINGS.map)
    if type(selected_map) is not str or selected_map not in _MAP_DIMENSIONS:
        raise ValueError("Unknown game map")

    width, height = _MAP_DIMENSIONS[selected_map]
    return GameSettings(
        width=width,
        height=height,
        ball_speed=float(ball_speed),
        paddle_height=paddle_height,
        power_ups=power_ups,
        map=selected_map,
    )
