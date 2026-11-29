from typing import Literal, TypedDict

Player = Literal["left", "right"]


class Position(TypedDict):
    x: float
    y: float


class ScoreState(TypedDict):
    left: int
    right: int


class GameState(TypedDict):
    ball: Position
    left_paddle: Position
    right_paddle: Position
    score: ScoreState
    winner: Player | None
    game_over: bool
