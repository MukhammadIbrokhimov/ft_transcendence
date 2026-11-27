import asyncio

from game_engine.engine import GameEngine


class GameRoom:
    def __init__(self) -> None:
        self.engine = GameEngine()
        self.left_input = 0
        self.right_input = 0
        self.connections: set[str] = set()
        self.loop_task: asyncio.Task[None] | None = None

    def set_inputs(self, left: int, right: int) -> None:
        self.left_input = max(-1, min(1, left))
        self.right_input = max(-1, min(1, right))

    def get_inputs(self) -> tuple[int, int]:
        return self.left_input, self.right_input

    def has_players(self) -> bool:
        return bool(self.connections)
