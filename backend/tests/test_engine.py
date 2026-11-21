from math import hypot

import pytest

from game_engine.engine import GameEngine
from game_engine.settings import GameSettings


def test_custom_settings_control_court_and_paddles() -> None:
    settings = GameSettings(
        width=960,
        height=480,
        ball_speed=8.0,
        ball_radius=12,
        paddle_width=20,
        paddle_height=80,
        paddle_speed=9,
        paddle_inset=24,
    )
    game = GameEngine(settings)

    assert (game.width, game.height) == (settings.width, settings.height)
    assert (game.ball.x, game.ball.y) == (settings.width / 2, settings.height / 2)
    assert game.ball.vx != 0 and game.ball.vy != 0
    assert hypot(game.ball.vx, game.ball.vy) == pytest.approx(settings.ball_speed)
    assert game.ball.radius == settings.ball_radius
    assert game.left_paddle.x == settings.paddle_inset
    assert game.right_paddle.x + game.right_paddle.width == settings.width - settings.paddle_inset
    for paddle in (game.left_paddle, game.right_paddle):
        assert (paddle.width, paddle.height) == (settings.paddle_width, settings.paddle_height)
        assert paddle.y == (settings.height - settings.paddle_height) // 2

    game.update(left_input=-1)
    assert (
        game.left_paddle.y
        == (settings.height - settings.paddle_height) // 2 - settings.paddle_speed
    )

    game.right_paddle.y = settings.height - settings.paddle_height - 1
    game.ball.y = settings.height - settings.ball_radius - 1
    game.ball.vy = settings.ball_speed
    game.update(right_input=1)
    assert game.right_paddle.y == settings.height - settings.paddle_height
    assert game.ball.y == settings.height - settings.ball_radius
    assert game.ball.vy == -settings.ball_speed


@pytest.mark.parametrize("direction", [-1, 1])
def test_update_scores_and_resets_after_ball_fully_leaves_court(direction: int) -> None:
    settings = GameSettings(width=960, height=480, ball_speed=8.0)
    game = GameEngine(settings)
    losing_paddle = game.left_paddle if direction == -1 else game.right_paddle
    start_x, start_y = losing_paddle.x, losing_paddle.y
    losing_paddle.x += 1
    losing_paddle.y += 30
    exit_x = -game.ball.radius if direction == -1 else game.width + game.ball.radius
    game.ball.vx = settings.ball_speed * direction
    game.ball.x = exit_x - game.ball.vx

    game.update()

    assert game.ball.x == exit_x
    assert (game.score.left, game.score.right) == (0, 0)
    assert (losing_paddle.x, losing_paddle.y) == (start_x + 1, start_y + 30)

    game.update()

    assert (game.score.left, game.score.right) == ((0, 1) if direction == -1 else (1, 0))
    assert (game.ball.x, game.ball.y) == (game.width / 2, game.height / 2)
    assert game.ball.vx * direction > 0
    assert game.ball.vy != 0
    assert hypot(game.ball.vx, game.ball.vy) == pytest.approx(settings.ball_speed)
    assert (losing_paddle.x, losing_paddle.y) == (start_x, start_y)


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
    game.ball.x = contact_x - 2 * direction
    game.ball.y = paddle.y + paddle.height / 2 + offset

    game.update()

    assert game.ball.x == contact_x
    assert game.ball.vx * direction < 0
    assert hypot(game.ball.vx, game.ball.vy) == pytest.approx(5)
    if offset == 0:
        assert game.ball.vy == 0
    else:
        assert game.ball.vy * offset > 0


@pytest.mark.parametrize("direction", [-1, 1])
@pytest.mark.parametrize("past_back_edge", [False, True])
def test_ball_past_paddle_face_continues_toward_goal(direction: int, past_back_edge: bool) -> None:
    game = GameEngine()
    paddle = game.left_paddle if direction == -1 else game.right_paddle
    if past_back_edge:
        back_x = paddle.x if direction == -1 else paddle.x + paddle.width
        game.ball.x = back_x + 2 * direction
    else:
        game.ball.x = paddle.x + paddle.width / 2
    game.ball.y = paddle.y + paddle.height / 2
    game.ball.vx = 5 * direction
    game.ball.vy = 0
    expected_x = game.ball.x + game.ball.vx

    game.update()

    assert game.ball.x == expected_x
    assert game.ball.vx == 5 * direction
    for _ in range(15):
        game.update()
    assert (game.score.left, game.score.right) == ((0, 1) if direction == -1 else (1, 0))


@pytest.mark.parametrize("direction", [-1, 1])
@pytest.mark.parametrize("vertical_direction", [-1, 1])
@pytest.mark.parametrize("moving_paddle", [False, True])
def test_paddle_top_and_bottom_hits_only_reverse_vertical_velocity(
    direction: int, vertical_direction: int, moving_paddle: bool
) -> None:
    game = GameEngine()
    paddle = game.left_paddle if direction == -1 else game.right_paddle
    edge_y = paddle.y if vertical_direction == 1 else paddle.y + paddle.height
    contact_y = edge_y - vertical_direction * game.ball.radius
    game.ball.x = paddle.x + paddle.width / 2
    game.ball.y = contact_y - 2 * vertical_direction
    game.ball.vx = 3 * direction
    game.ball.vy = 4 * vertical_direction
    expected_x = game.ball.x + game.ball.vx

    paddle_input = -vertical_direction if moving_paddle else 0
    game.update(
        left_input=paddle_input if direction == -1 else 0,
        right_input=paddle_input if direction == 1 else 0,
    )

    assert (game.ball.x, game.ball.y) == (expected_x, contact_y + paddle_input * paddle.speed)
    assert game.ball.vx == 3 * direction
    assert game.ball.vy == -4 * vertical_direction


def test_update_finishes_idle_match_and_freezes_final_state() -> None:
    game = GameEngine()

    tick_limit = 2_000
    for _ in range(tick_limit):
        game.update()
        if game.game_over:
            break

    assert game.game_over, f"Idle match did not finish within {tick_limit} ticks"
    winner = "left" if game.score.left == 5 else "right"
    assert max(game.score.left, game.score.right) == 5
    assert min(game.score.left, game.score.right) < 5
    final_state = game.get_state()
    assert final_state["winner"] == winner

    game.update(left_input=-1, right_input=1)

    assert game.get_state() == final_state
