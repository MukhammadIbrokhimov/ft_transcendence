import asyncio
import logging
from collections.abc import Awaitable, Callable
from time import monotonic

from game_engine.ai import PongAI
from game_engine.engine import GameEngine
from game_engine.settings import DEFAULT_SETTINGS, GameSettings
from game_engine.state import GameState, Player

from .loop import TICK_RATE, run_game_loop
from .messages import EndMessage, InputAck, ServerMessage

logger = logging.getLogger(__name__)


class GameRoom:
    def __init__(
        self,
        required_players: int = 1,
        settings: GameSettings = DEFAULT_SETTINGS,
        *,
        versus_ai: bool = False,
    ) -> None:
        self.required_players = required_players
        self.online_user_ids: tuple[int, ...] = ()
        self.player_sides: dict[str, Player] = {}
        self.senders: dict[str, Callable[[ServerMessage], Awaitable[None]]] = {}
        self.engine = GameEngine(settings)
        self.ai = PongAI(TICK_RATE) if versus_ai else None
        self.left_input = 0
        self.right_input = 0
        self.next_state_seq = 0
        self.input_ack: InputAck = {"left": None, "right": None}
        self.connections: set[str] = set()
        self.reconnect_deadlines: dict[Player, float] = {}
        self.reconnect_tasks: dict[Player, asyncio.Task[None]] = {}
        self.loop_task: asyncio.Task[None] | None = None
        self._stop_requested = False
        self.match_id: int | None = None
        self.finished = False
        self.pending_result: EndMessage | None = None
        self.finish_lock = asyncio.Lock()

    def set_inputs(self, left: int, right: int) -> None:
        self.left_input = max(-1, min(1, left))
        self.right_input = max(-1, min(1, right))

    def set_local_inputs(self, left: int, right: int) -> None:
        self.set_inputs(left, right if self.ai is None else self.right_input)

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

    def _inputs_for_tick(self) -> tuple[int, int]:
        if self.ai is not None:
            direction = self.ai.get_direction(monotonic(), self.engine.get_state)
            self.set_inputs(self.left_input, direction)
        return self.get_inputs()

    def has_players(self) -> bool:
        return self.pending_result is None and len(self.connections) >= self.required_players

    def remove_connection(self, channel_name: str) -> None:
        self.connections.discard(channel_name)
        self.senders.pop(channel_name, None)
        self.player_sides.pop(channel_name, None)

    def cancel_reconnect(self, side: Player) -> None:
        self.reconnect_deadlines.pop(side, None)
        task = self.reconnect_tasks.pop(side, None)
        if task is not None and not task.done() and task is not asyncio.current_task():
            task.cancel()

    def cancel_reconnects(self) -> None:
        for side in self.reconnect_deadlines.keys() | self.reconnect_tasks.keys():
            self.cancel_reconnect(side)

    def _should_run(self) -> bool:
        return not self._stop_requested and self.has_players()

    def start(
        self,
        broadcast: Callable[[GameState], Awaitable[None]],
    ) -> None:
        if self.loop_task is not None and not self.loop_task.done():
            return

        if not self.has_players() or self.engine.game_over or self.finished:
            return

        self._stop_requested = False
        task = asyncio.create_task(
            run_game_loop(
                engine=self.engine,
                get_inputs=self._inputs_for_tick,
                broadcast=broadcast,
                has_players=self._should_run,
            )
        )
        self.loop_task = task
        task.add_done_callback(self._loop_done)

    def _loop_done(self, task: asyncio.Task[None]) -> None:
        if self.loop_task is task:
            self.loop_task = None

        if not task.cancelled() and (error := task.exception()) is not None:
            logger.error("Game loop failed for match %s", self.match_id, exc_info=error)

    async def stop(self) -> None:
        task = self.loop_task

        if task is None:
            return

        self._stop_requested = True
        if task is asyncio.current_task():
            return

        if not task.done() and not task.cancelling():
            task.cancel()

        await asyncio.wait((task,))
