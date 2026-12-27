from collections.abc import Callable
from dataclasses import dataclass
from math import copysign, inf, sqrt
from random import Random
from typing import Literal

from .state import GameState

type Direction = Literal[-1, 0, 1]


@dataclass(frozen=True)
class _BallObservation:
    x: float
    y: float
    score: tuple[int, int]
    at: float


class PongAI:
    """Plan the right player's key presses from one visible snapshot per second."""

    def __init__(self, ticks_per_second: int, *, rng: Random | None = None) -> None:
        self._ticks_per_second = ticks_per_second
        self._rng = rng if rng is not None else Random()
        self._next_observation = -inf
        self._previous_ball: _BallObservation | None = None
        self._direction: Direction = 0
        self._press_at = 0.0
        self._release_at = 0.0

    def get_direction(self, now: float, observe: Callable[[], GameState]) -> Direction:
        if now >= self._next_observation:
            self._next_observation = now + 1.0
            self._plan_key_press(now, observe())

        if self._press_at <= now < self._release_at:
            return self._direction
        return 0

    def _plan_key_press(self, now: float, state: GameState) -> None:
        aim_point = self._aim_point(now, state)
        self._direction = 0
        # A glance sometimes leads to no reaction at all.
        if self._rng.random() < 0.12:
            return

        settings = state["settings"]
        half_paddle = settings["paddle_height"] / 2
        aim_point += self._rng.uniform(-0.2, 0.2) * settings["paddle_height"]
        target = max(half_paddle, min(aim_point, settings["height"] - half_paddle))
        distance = target - (state["right_paddle"]["y"] + half_paddle)
        paddle_step = settings["paddle_speed"]
        if abs(distance) < paddle_step:
            return

        self._direction = 1 if distance > 0 else -1
        self._press_at = now + self._rng.uniform(0.08, 0.20)
        hold_time = min(0.7, abs(distance) / (paddle_step * self._ticks_per_second))
        self._release_at = self._press_at + hold_time

    def _aim_point(self, now: float, state: GameState) -> float:
        ball = state["ball"]
        score = state["score"]
        rally_score = (score["left"], score["right"])
        previous = self._previous_ball
        self._previous_ball = _BallObservation(ball["x"], ball["y"], rally_score, now)

        settings = state["settings"]
        radius = settings["ball_radius"]
        remaining = state["right_paddle"]["x"] - radius - ball["x"]
        if remaining <= 0:
            return ball["y"]

        bottom = settings["height"] - radius
        if previous is None or previous.score != rally_score:
            # The serve starts at the center. That gives us a direction before a second look.
            dx = ball["x"] - settings["width"] / 2
            dy = ball["y"] - settings["height"] / 2
            lookahead = inf
            shot_offset = 0.0
        else:
            elapsed = now - previous.at
            if elapsed >= 1.5:
                return ball["y"]

            dx = ball["x"] - previous.x
            dy = ball["y"] - previous.y
            travelled = settings["ball_speed"] * self._ticks_per_second * elapsed
            if 0 < dx <= travelled:
                # Compare a straight path and one bounce against the visible ball speed.
                vertical_travel = sqrt(travelled**2 - dx**2)
                from_top = ball["y"] + previous.y - 2 * radius
                from_bottom = ball["y"] + previous.y - 2 * bottom
                dy = min(
                    (dy, from_top, from_bottom), key=lambda path: abs(abs(path) - vertical_travel)
                )
            lookahead = 2.0
            shot_offset = 0.26 * settings["paddle_height"]

        if dx <= 0:
            return ball["y"]

        projected = ball["y"] + dy * min(remaining / dx, lookahead)
        span = bottom - radius
        impact = bottom - abs((projected - radius) % (2 * span) - span)

        # A slightly off-center hit during a rally sends the ball away from the other paddle.
        left_center = state["left_paddle"]["y"] + settings["paddle_height"] / 2
        return impact - copysign(shot_offset, impact - left_center)
