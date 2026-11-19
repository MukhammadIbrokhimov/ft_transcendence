from types import SimpleNamespace

from game_engine.collision import (
    ball_hits_paddle,
    check_wall_collision,
)


def test_ball_hits_paddle() -> None:
    ball = SimpleNamespace(x=105, y=150, radius=10)
    paddle = SimpleNamespace(x=100, y=100, width=20, height=100)

    assert ball_hits_paddle(ball, paddle) is True


def test_ball_misses_paddle() -> None:
    ball = SimpleNamespace(x=300, y=150, radius=10)
    paddle = SimpleNamespace(x=100, y=100, width=20, height=100)

    assert ball_hits_paddle(ball, paddle) is False


def test_ball_touches_paddle_edge() -> None:
    ball = SimpleNamespace(x=130, y=150, radius=10)
    paddle = SimpleNamespace(x=100, y=100, width=20, height=100)

    assert ball_hits_paddle(ball, paddle) is True


class FakeBall:
    def __init__(self, y, vy, radius=10) -> None:
        self.y = y
        self.vy = vy
        self.radius = radius

    def bounce_y(self) -> None:
        self.vy = -self.vy


def test_top_wall_collision() -> None:
    ball = FakeBall(y=5, vy=-4)

    check_wall_collision(ball, height=600)

    assert ball.y == 10
    assert ball.vy == 4


def test_bottom_wall_collision() -> None:
    ball = FakeBall(y=595, vy=4)

    check_wall_collision(ball, height=600)

    assert ball.y == 590
    assert ball.vy == -4


def test_no_wall_collision() -> None:
    ball = FakeBall(y=300, vy=4)

    check_wall_collision(ball, height=600)

    assert ball.y == 300
    assert ball.vy == 4
