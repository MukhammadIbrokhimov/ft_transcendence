from random import Random

import pytest

from game_engine import ball
from game_engine.ai import PongAI
from game_engine.engine import GameEngine
from game_engine.settings import GameSettings
from game_engine.state import GameState, Player


def test_ai_samples_at_most_once_a_second_without_catching_up() -> None:
    ai = PongAI(60, rng=Random(1))
    state = GameEngine().get_state()
    observations: list[float] = []

    def observe() -> GameState:
        observations.append(now)
        return state

    for now in (0.0, 0.17, 0.99, 1.0, 1.15, 4.2, 4.21, 5.19, 5.21):
        ai.get_direction(now, observe)

    assert observations == [0.0, 1.0, 4.2, 5.21]


def test_ai_holds_and_releases_a_key_from_its_sampled_view() -> None:
    ai = PongAI(60, rng=Random(1))
    game = GameEngine(GameSettings(width=960, height=480, paddle_height=150, paddle_speed=10))
    game.ball.y = 455

    assert ai.get_direction(0.0, game.get_state) == 0
    assert ai.get_direction(0.18, game.get_state) == 1

    # The ball moves to the opposite side before the next permitted look.
    game.ball.y = 40
    assert ai.get_direction(0.42, game.get_state) == 1
    assert ai.get_direction(0.45, game.get_state) == 0
    assert ai.get_direction(1.0, game.get_state) == 0
    assert ai.get_direction(1.2, game.get_state) == -1


def test_ai_can_hesitate_or_aim_in_the_wrong_direction() -> None:
    game = GameEngine()
    game.ball.y = 500
    hesitant_ai = PongAI(60, rng=Random(31))
    assert hesitant_ai.get_direction(0.0, game.get_state) == 0
    assert hesitant_ai.get_direction(0.3, game.get_state) == 0

    game.ball.y = 297
    inaccurate_ai = PongAI(60, rng=Random(0))
    assert inaccurate_ai.get_direction(0.0, game.get_state) == 0
    assert inaccurate_ai.get_direction(0.15, game.get_state) == 1


def test_ai_accounts_for_a_wall_bounce_within_the_same_rally() -> None:
    game = GameEngine()
    ai = PongAI(60, rng=Random(1))
    game.right_paddle.y = 450
    game.ball.x, game.ball.y = 395, 440
    ai.get_direction(0.0, game.get_state)

    # The ball is lower on screen after a bounce but is now moving back up.
    game.ball.x, game.ball.y = 625, 560
    assert ai.get_direction(1.0, game.get_state) == 0
    assert ai.get_direction(1.2, game.get_state) == -1


@pytest.mark.parametrize("after_point", [False, True])
def test_ai_predicts_a_serve_from_the_center_on_its_first_look(after_point: bool) -> None:
    game = GameEngine(GameSettings(width=960, height=480))
    ai = PongAI(60, rng=Random(1))
    game.right_paddle.y = 290

    if after_point:
        game.ball.x, game.ball.y = 650, 400
        ai.get_direction(0.0, game.get_state)
        game.score.add_point("left")

    now = 1.0 if after_point else 0.0
    # The current ball is above the paddle center, but the serve will arrive below it.
    game.ball.x, game.ball.y = 580, 285
    assert ai.get_direction(now, game.get_state) == 0
    assert ai.get_direction(now + 0.2, game.get_state) == 1


def test_ai_wins_and_loses_against_a_sampled_opponent(monkeypatch: pytest.MonkeyPatch) -> None:
    winners: set[Player] = set()
    for seed in range(12):
        serve_rng = Random(seed)
        monkeypatch.setattr(ball, "choice", serve_rng.choice)
        monkeypatch.setattr(ball, "uniform", serve_rng.uniform)
        game = GameEngine()
        ai = PongAI(60, rng=Random(1000 + seed))
        left_direction = 0
        left_release_tick = 0

        for tick in range(240 * 60):
            # The opponent looks every 500 ms and moves with the same held keys.
            if tick % 30 == 0:
                state = game.get_state()
                center = state["left_paddle"]["y"] + game.settings.paddle_height / 2
                distance = state["ball"]["y"] - center
                left_direction = 1 if distance > 0 else -1
                left_release_tick = tick + round(abs(distance) / game.settings.paddle_speed)

            left = left_direction if tick < left_release_tick else 0
            right = ai.get_direction(tick / 60, game.get_state)
            game.update(left, right)
            if game.game_over:
                break

        winner = game.score.get_winner()
        assert winner is not None, f"Match {seed} did not finish in four minutes of simulated play"
        winners.add(winner)

    assert winners == {"left", "right"}
