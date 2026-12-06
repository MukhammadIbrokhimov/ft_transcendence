import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress

from game_engine.engine import GameEngine
from game_engine.state import GameState, Player

from .loop import run_game_loop
from .messages import InputAck, ServerMessage


class GameRoom:
    def __init__(self, required_players: int = 1) -> None:
        self.required_players = required_players
        self.online_user_ids: tuple[int, ...] = ()
        self.player_sides: dict[str, Player] = {}
        self.senders: dict[str, Callable[[ServerMessage], Awaitable[None]]] = {}
        self.engine = GameEngine()
        self.left_input = 0
        self.right_input = 0
        self.next_state_seq = 0
        self.input_ack: InputAck = {"left": None, "right": None}
        self.connections: set[str] = set()
        self.loop_task: asyncio.Task[None] | None = None
        self.match_id: int | None = None
        self.finished = False
        self.finishing = False
        self.finish_lock = asyncio.Lock()

    def set_inputs(self, left: int, right: int) -> None:
        self.left_input = max(-1, min(1, left))
        self.right_input = max(-1, min(1, right))

    def set_player_input(
        self, channel_name: str, direction: int, input_seq: int | None = None
    ) -> None:
        side = self.player_sides.get(channel_name)
        if side is None:
            return

        previous_seq = self.input_ack[side]
        if previous_seq is not None and (input_seq is None or input_seq <= previous_seq):
            return

        self.input_ack[side] = input_seq
        if side == "left":
            self.left_input = max(-1, min(1, direction))
        else:
            self.right_input = max(-1, min(1, direction))

    def get_inputs(self) -> tuple[int, int]:
        return self.left_input, self.right_input

    def has_players(self) -> bool:
        return not self.finishing and len(self.connections) >= self.required_players

    def start(
        self,
        broadcast: Callable[[GameState], Awaitable[None]],
    ) -> None:
        if self.loop_task is not None and not self.loop_task.done():
            return

        if not self.has_players() or self.engine.game_over or self.finished:
            return

        self.loop_task = asyncio.create_task(
            run_game_loop(
                engine=self.engine,
                get_inputs=self.get_inputs,
                broadcast=broadcast,
                has_players=self.has_players,
            )
        )

    async def stop(self) -> None:
        task = self.loop_task

        if task is None:
            return

        if task is asyncio.current_task():
            self.loop_task = None
            return

        task.cancel()

        try:
            with suppress(asyncio.CancelledError):
                await task
        finally:
            self.loop_task = None
