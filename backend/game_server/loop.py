import asyncio
from collections.abc import Awaitable, Callable
from time import monotonic

from game_engine.engine import GameEngine
from game_engine.state import GameState

TICK_RATE = 60
TICK_INTERVAL = 1 / TICK_RATE


async def run_game_loop(
    engine: GameEngine,
    get_inputs: Callable[[], tuple[int, int]],
    broadcast: Callable[[GameState], Awaitable[None]],
    has_players: Callable[[], bool],
) -> None:
    next_tick = monotonic()

    while has_players() and not engine.game_over:
        left_input, right_input = get_inputs()

        engine.update(left_input, right_input)

        await broadcast(engine.get_state())

        if engine.game_over:
            return

        next_tick += TICK_INTERVAL
        await asyncio.sleep(max(0.0, next_tick - monotonic()))
