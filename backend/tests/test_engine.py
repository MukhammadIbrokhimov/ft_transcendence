from math import hypot

import pytest

from game_engine.engine import GameEngine


@pytest.mark.parametrize("direction", [-1, 1])
def test_serve_after_point_goes_toward_losing_paddle(direction: int) -> None:
    game = GameEngine()
    game.ball.x = -game.ball.radius if direction == -1 else game.width + game.ball.radius
    game.ball.vx = 5 * direction

    game.update()

    assert (game.score.left, game.score.right) == ((0, 1) if direction == -1 else (1, 0))
    assert (game.ball.x, game.ball.y) == (game.width / 2, game.height / 2)
    assert game.ball.vx * direction > 0
    assert game.ball.vy != 0


@pytest.mark.parametrize("direction", [-1, 1])
@pytest.mark.parametrize("offset", [-50, 0, 50])
def test_paddle_hit_changes_angle_based_on_contact(direction: int, offset: int) -> None:
    game = GameEngine()
    paddle = game.left_paddle if direction == -1 else game.right_paddle
    contact_x = (
        paddle.x + paddle.width + game.ball.radius
        if direction == -1
        else (paddle.x - game.ball.radius)
    )
    game.ball.vx = 5 * direction
    game.ball.vy = 0
    game.ball.x = contact_x - game.ball.vx
    game.ball.y = paddle.y + paddle.height / 2 + offset

    game.update()

    assert game.ball.vx * direction < 0
    assert hypot(game.ball.vx, game.ball.vy) == pytest.approx(5)
    if offset == 0:
        assert game.ball.vy == 0
    else:
        assert game.ball.vy * offset > 0


def test_idle_match_finishes() -> None:
    game = GameEngine()

    for _ in range(2_000):
        game.update()
        if game.game_over:
            break

    assert game.game_over
    assert game.score.get_winner() is not None
