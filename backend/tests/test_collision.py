from game_engine.ball import Ball
from game_engine.collision import ball_hits_paddle, check_wall_collision
from game_engine.paddle import Paddle


def test_ball_hits_paddle() -> None:
    ball = Ball()
    paddle = Paddle(x=100)

    ball.x = 105
    ball.y = 150

    paddle.y = 100

    assert ball_hits_paddle(ball, paddle) is True


def test_ball_misses_paddle() -> None:
    ball = Ball()
    paddle = Paddle(x=100)

    ball.x = 300
    ball.y = 150

    assert ball_hits_paddle(ball, paddle) is False


def test_ball_touches_paddle_edge() -> None:
    ball = Ball()
    paddle = Paddle(x=100)

    ball.x = paddle.x + paddle.width + ball.radius
    ball.y = paddle.y + paddle.height // 2

    assert ball_hits_paddle(ball, paddle) is True


def test_top_wall_collision() -> None:
    ball = Ball()
    ball.y = 5
    ball.vy = -4

    check_wall_collision(ball, height=600)

    assert ball.y == ball.radius
    assert ball.vy == 4


def test_bottom_wall_collision() -> None:
    ball = Ball()
    ball.y = 595
    ball.vy = 4

    check_wall_collision(ball, height=600)

    assert ball.y == 600 - ball.radius
    assert ball.vy == -4


def test_no_wall_collision() -> None:
    ball = Ball()
    ball.y = 300
    ball.vy = 4

    check_wall_collision(ball, height=600)

    assert ball.y == 300
    assert ball.vy == 4
