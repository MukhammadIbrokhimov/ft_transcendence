from typing import Literal, NotRequired, TypedDict

from game_engine.settings import GameSettingsPayload
from game_engine.state import GameState, Player, ScoreState

Direction = Literal[-1, 0, 1]
EndReason = Literal["win", "forfeit"]
GameMode = Literal["local", "online", "ai", "tournament"]
ResumeError = Literal["resume_pending", "resume_unavailable"]
MAX_INPUT_SEQ = (1 << 53) - 1


class JoinMessage(TypedDict):
    type: Literal["join"]
    mode: GameMode
    match_id: NotRequired[int]
    settings: NotRequired[GameSettingsPayload]


class ResumeMessage(TypedDict):
    type: Literal["resume"]
    match_id: int


class InputMessage(TypedDict):
    type: Literal["input"]
    left: Direction
    right: Direction
    input_seq: NotRequired[int]


class LeaveMessage(TypedDict):
    type: Literal["leave"]


class WaitingMessage(TypedDict):
    type: Literal["waiting"]


class MatchedMessage(TypedDict):
    type: Literal["matched"]
    side: Player
    match_id: int


class PausedMessage(TypedDict):
    type: Literal["paused"]


class ResumedMessage(TypedDict):
    type: Literal["resumed"]
    side: Player
    input_ack: int | None


class ErrorMessage(TypedDict):
    type: Literal["error"]
    code: (
        Literal[
            "already_queued",
            "already_in_match",
            "match_save_failed",
            "cannot_join",
            "invalid_settings",
            "socket_used",
        ]
        | ResumeError
    )


class InputAck(TypedDict):
    left: int | None
    right: int | None


class StateMessage(TypedDict):
    type: Literal["state"]
    state: GameState
    state_seq: NotRequired[int]
    input_ack: NotRequired[InputAck]


class EndMessage(TypedDict):
    type: Literal["end"]
    winner: Player
    score: ScoreState
    reason: EndReason


ClientMessage = JoinMessage | ResumeMessage | InputMessage | LeaveMessage
ServerMessage = (
    WaitingMessage
    | MatchedMessage
    | PausedMessage
    | ResumedMessage
    | ErrorMessage
    | StateMessage
    | EndMessage
)
