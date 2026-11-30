import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress

from game_engine.engine import GameEngine
from game_engine.state import GameState

from .loop import run_game_loop


class GameRoom:
    def __init__(self) -> None:
        self.engine = GameEngine()
        self.left_input = 0
        self.right_input = 0
        self.connections: set[str] = set()
        self.loop_task: asyncio.Task[None] | None = None
        self.match_id: int | None = None
        self.finished = False
        self.finish_lock = asyncio.Lock()

    def set_inputs(self, left: int, right: int) -> None:
        self.left_input = max(-1, min(1, left))
        self.right_input = max(-1, min(1, right))

    def get_inputs(self) -> tuple[int, int]:
        return self.left_input, self.right_input

    def has_players(self) -> bool:
        return bool(self.connections)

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
