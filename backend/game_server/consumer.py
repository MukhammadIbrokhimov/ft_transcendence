from channels.generic.websocket import AsyncJsonWebsocketConsumer

from game_engine.state import GameState

from .messages import EndMessage, StateMessage
from .room import GameRoom


class GameConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self) -> None:
        if not self.scope["user"].is_authenticated:
            await self.close()
            return

        self.room = GameRoom()
        await self.accept()

    async def receive_json(
        self,
        content: object,
        **kwargs: object,
    ) -> None:
        if not isinstance(content, dict):
            return

        message_type = content.get("type")

        if message_type == "join":
            if content.get("mode") != "local":
                return

            self.room.connections.add(self.channel_name)
            self.room.start(self.broadcast)

        elif message_type == "input":
            if not self.room.has_players():
                return

            left = content.get("left")
            right = content.get("right")

            if type(left) is not int or type(right) is not int:
                return

            if left not in (-1, 0, 1) or right not in (-1, 0, 1):
                return

            self.room.set_inputs(left, right)

    async def broadcast(self, state: GameState) -> None:
        message: StateMessage = {
            "type": "state",
            "state": state,
        }

        await self.send_json(message)

        winner = state["winner"]

        if state["game_over"] and winner is not None:
            end_message: EndMessage = {
                "type": "end",
                "winner": winner,
                "score": state["score"],
                "reason": "win",
            }

            await self.send_json(end_message)

    async def disconnect(self, close_code: int) -> None:
        if not hasattr(self, "room"):
            return

        self.room.connections.discard(self.channel_name)
        await self.room.stop()
