from typing import Literal, TypedDict

from game_engine.state import GameState, Player, ScoreState

Direction = Literal[-1, 0, 1]
EndReason = Literal["win", "forfeit"]
GameMode = Literal["local", "online"]


class JoinMessage(TypedDict):
    type: Literal["join"]
    mode: GameMode


class InputMessage(TypedDict):
    type: Literal["input"]
    left: Direction
    right: Direction


class LeaveMessage(TypedDict):
    type: Literal["leave"]


class WaitingMessage(TypedDict):
    type: Literal["waiting"]


class MatchedMessage(TypedDict):
    type: Literal["matched"]
    side: Player


class StateMessage(TypedDict):
    type: Literal["state"]
    state: GameState


class EndMessage(TypedDict):
    type: Literal["end"]
    winner: Player
    score: ScoreState
    reason: EndReason


ClientMessage = JoinMessage | InputMessage | LeaveMessage
ServerMessage = WaitingMessage | MatchedMessage | StateMessage | EndMessage
