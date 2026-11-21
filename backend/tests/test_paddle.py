import pytest

from game_engine.paddle import Paddle


@pytest.mark.parametrize("direction", [-1, 0, 1])
def test_move_accepts_valid_directions(direction: int) -> None:
    paddle = Paddle(x=30)
    start_y = paddle.y

    paddle.move(direction)

    assert paddle.y == start_y + direction * paddle.speed


@pytest.mark.parametrize("direction", [100, -2, 0.5, 1.0, "1", True, None, [1]])
def test_move_ignores_invalid_directions(direction: object) -> None:
    paddle = Paddle(x=30)
    start_y = paddle.y

    paddle.move(direction)

    assert paddle.y == start_y
