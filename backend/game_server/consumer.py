import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from game_engine.state import GameState, Player
from users.models import Match, MatchPlayer, User
from users.services import MatchParticipant, create_match, finish_match

from .messages import EndMessage, EndReason, StateMessage
from .room import GameRoom


class GameConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self) -> None:
        if not self.scope["user"].is_authenticated:
            await self.close()
            return

        self.room = GameRoom()
        await self.accept()

    async def receive(
        self,
        text_data: str | None = None,
        bytes_data: bytes | None = None,
        **kwargs: object,
    ) -> None:
        if text_data is None:
            return

        try:
            content = await self.decode_json(text_data)
        except json.JSONDecodeError:
            return

        await self.receive_json(content, **kwargs)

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

            await self.join_room()

        elif message_type == "leave":
            await self.leave_room(notify=True)

        elif message_type == "input":
            if not self.room.has_players() or self.room.finished:
                return

            left = content.get("left")
            right = content.get("right")

            if type(left) is not int or type(right) is not int:
                return

            if left not in (-1, 0, 1) or right not in (-1, 0, 1):
                return

            self.room.set_inputs(left, right)

    async def join_room(self) -> None:
        if self.room.match_id is not None or self.room.finished:
            return

        user = self.scope["user"]

        if not isinstance(user, User):
            return

        match = await database_sync_to_async(create_match)(
            user,
            MatchParticipant(
                player_type=MatchPlayer.PlayerType.GUEST,
                guest_name="Player 2",
            ),
            play_mode=Match.PlayMode.LOCAL,
        )

        self.room.match_id = match.id
        self.room.connections.add(self.channel_name)
        self.room.start(self.broadcast)

    async def broadcast(self, state: GameState) -> None:
        message: StateMessage = {
            "type": "state",
            "state": state,
        }

        await self.send_json(message)

        winner = state["winner"]

        if state["game_over"] and winner is not None:
            await self.finish_room(winner, "win", notify=True)

    async def finish_room(
        self,
        winner: Player,
        reason: EndReason,
        notify: bool,
    ) -> None:
        async with self.room.finish_lock:
            if self.room.finished or self.room.match_id is None:
                return

            state = self.room.engine.get_state()
            score = state["score"]

            if state["game_over"] and state["winner"] is not None:
                winner = state["winner"]
                reason = "win"

            self.room.engine.game_over = True

            if reason == "win":
                await database_sync_to_async(finish_match)(
                    self.room.match_id,
                    score1=score["left"],
                    score2=score["right"],
                    end_reason=Match.EndReason.SCORE,
                )
            else:
                await database_sync_to_async(finish_match)(
                    self.room.match_id,
                    score1=score["left"],
                    score2=score["right"],
                    end_reason=Match.EndReason.FORFEIT,
                    winner_slot=1 if winner == "left" else 2,
                )

            self.room.finished = True
            self.room.connections.clear()

        await self.room.stop()

        if notify:
            end_message: EndMessage = {
                "type": "end",
                "winner": winner,
                "score": score,
                "reason": reason,
            }

            await self.send_json(end_message)

    async def leave_room(self, notify: bool) -> None:
        if self.room.match_id is None:
            return

        state = self.room.engine.get_state()
        winner = state["winner"]

        if state["game_over"] and winner is not None:
            await self.finish_room(winner, "win", notify)
        else:
            await self.finish_room("right", "forfeit", notify)

    async def disconnect(self, close_code: int) -> None:
        if not hasattr(self, "room"):
            return

        try:
            await self.leave_room(notify=False)
        finally:
            self.room.connections.discard(self.channel_name)
            await self.room.stop()
