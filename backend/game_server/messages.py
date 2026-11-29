from typing import Literal, TypedDict

from game_engine.state import GameState, Player, ScoreState

Direction = Literal[-1, 0, 1]
EndReason = Literal["win", "forfeit"]


class JoinMessage(TypedDict):
    type: Literal["join"]
    mode: Literal["local"]


class InputMessage(TypedDict):
    type: Literal["input"]
    left: Direction
    right: Direction


class LeaveMessage(TypedDict):
    type: Literal["leave"]


class StateMessage(TypedDict):
    type: Literal["state"]
    state: GameState


class EndMessage(TypedDict):
    type: Literal["end"]
    winner: Player
    score: ScoreState
    reason: EndReason


ClientMessage = JoinMessage | InputMessage | LeaveMessage
ServerMessage = StateMessage | EndMessage
