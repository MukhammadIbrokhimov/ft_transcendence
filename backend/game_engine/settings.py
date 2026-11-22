from dataclasses import dataclass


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


DEFAULT_SETTINGS = GameSettings()
