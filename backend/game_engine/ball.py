from math import cos, radians, sin
from random import choice, uniform


class Ball:
    def __init__(self) -> None:
        self.x = 100.0
        self.y = 100.0
        self.vx = 5.0
        self.vy = 5.0
        self.radius = 10

    def move(self) -> None:
        self.x += self.vx
        self.y += self.vy

    def bounce_y(self) -> None:
        self.vy *= -1

    def reset(self, x: float, y: float, direction: int) -> None:
        angle = radians(uniform(12, 30)) * choice((-1, 1))
        speed = 5
        self.x = x
        self.y = y
        self.vx = direction * speed * cos(angle)
        self.vy = speed * sin(angle)
