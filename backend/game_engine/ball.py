from math import cos, radians, sin
from random import choice, uniform

from .settings import DEFAULT_SETTINGS, GameSettings


class Ball:
    x: float
    y: float
    vx: float
    vy: float

    def __init__(self, settings: GameSettings = DEFAULT_SETTINGS) -> None:
        self.radius = settings.ball_radius
        self._serve_speed = settings.ball_speed
        self.reset(settings.width / 2, settings.height / 2, direction=choice((-1, 1)))

    def move(self) -> None:
        self.x += self.vx
        self.y += self.vy

    def bounce_y(self) -> None:
        self.vy *= -1

    def reset(self, x: float, y: float, direction: int) -> None:
        angle = radians(uniform(12, 30)) * choice((-1, 1))
        self.x = x
        self.y = y
        self.vx = direction * self._serve_speed * cos(angle)
        self.vy = self._serve_speed * sin(angle)
