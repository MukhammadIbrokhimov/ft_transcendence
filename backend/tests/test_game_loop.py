import asyncio

from game_engine.engine import GameEngine
from game_engine.state import GameState
from game_server.loop import run_game_loop


def test_loop_stops_when_room_is_empty() -> None:
    engine = GameEngine()
    states: list[GameState] = []

    def get_inputs() -> tuple[int, int]:
        return 0, 0

    async def broadcast(state: GameState) -> None:
        states.append(state)

    def has_players() -> bool:
        return len(states) < 5

    asyncio.run(
        run_game_loop(
            engine,
            get_inputs,
            broadcast,
            has_players,
        )
    )

    assert len(states) == 5
