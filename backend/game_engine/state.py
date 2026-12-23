from typing import Literal, TypedDict

from .settings import SettingsState

Player = Literal["left", "right"]


class Position(TypedDict):
    x: float
    y: float


class ScoreState(TypedDict):
    left: int
    right: int


class GameState(TypedDict):
    settings: SettingsState
    ball: Position
    left_paddle: Position
    right_paddle: Position
    score: ScoreState
    winner: Player | None
    game_over: bool
