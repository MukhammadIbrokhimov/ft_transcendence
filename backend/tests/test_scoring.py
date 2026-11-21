import pytest

from game_engine.score import Score


def test_initial_score() -> None:
    score = Score()

    assert score.left == 0
    assert score.right == 0
    assert score.get_winner() is None


def test_left_player_scores() -> None:
    score = Score()

    score.add_point("left")

    assert score.left == 1
    assert score.right == 0


def test_right_player_scores() -> None:
    score = Score()

    score.add_point("right")

    assert score.left == 0
    assert score.right == 1


def test_no_winner_at_four_points() -> None:
    score = Score()

    for _ in range(4):
        score.add_point("left")

    assert score.get_winner() is None


def test_left_player_wins_at_five() -> None:
    score = Score()

    for _ in range(5):
        score.add_point("left")

    assert score.get_winner() == "left"


def test_right_player_wins_at_five() -> None:
    score = Score()

    for _ in range(5):
        score.add_point("right")

    assert score.get_winner() == "right"


def test_invalid_player() -> None:
    score = Score()

    with pytest.raises(ValueError):
        score.add_point("unknown")
