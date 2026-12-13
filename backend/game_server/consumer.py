import asyncio
import json
import logging

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from game_engine.state import GameState, Player
from users.models import Match, MatchPlayer, User
from users.services import MatchParticipant, cancel_match, create_match, finish_match

from .matchmaking import MatchmakingQueue, WaitingPlayer
from .messages import (
    MAX_INPUT_SEQ,
    EndMessage,
    EndReason,
    ErrorMessage,
    MatchedMessage,
    StateMessage,
    WaitingMessage,
)
from .room import GameRoom

logger = logging.getLogger(__name__)


class GameConsumer(AsyncJsonWebsocketConsumer):
    matchmaking = MatchmakingQueue()
    matchmaking_lock = asyncio.Lock()
    waiting_consumers: dict[str, "GameConsumer"] = {}
    active_user_ids: set[int] = set()

    async def connect(self) -> None:
        if not self.scope["user"].is_authenticated:
            await self.close()
            return

        self.room = GameRoom()
        self.waiting = False
        self.side: Player | None = None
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
            mode = content.get("mode")

            if mode == "local" and not self.waiting:
                await self.join_room()
            elif mode == "online":
                await self.join_online()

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

            if self.side is None:
                self.room.set_inputs(left, right)
            else:
                input_seq: int | None = None
                if "input_seq" in content:
                    seq = content["input_seq"]
                    if type(seq) is not int or not 0 <= seq <= MAX_INPUT_SEQ:
                        return
                    input_seq = seq

                direction = left if self.side == "left" else right
                self.room.set_player_input(self.channel_name, direction, input_seq)

    async def join_online(self) -> None:
        async with self.matchmaking_lock:
            user = self.scope["user"]

            if not isinstance(user, User) or not user.is_active:
                return

            if user.id in self.active_user_ids:
                await self.send_queue_response({"type": "error", "code": "already_in_match"})
                return

            if self.room.match_id is not None or self.room.finished:
                return

            player = WaitingPlayer(user=user, channel_name=self.channel_name)
            result = self.matchmaking.join(player)

            if result == "queued":
                await self.register_waiting()
                return

            if result == "duplicate":
                await self.send_queue_response({"type": "error", "code": "already_queued"})
                return

            _, first, second = result
            opponent = self.waiting_consumers[first.channel_name]

            try:
                match = await database_sync_to_async(create_match)(
                    first.user,
                    second.user,
                    play_mode=Match.PlayMode.ONLINE,
                )
            except Exception:
                self.matchmaking.join(first)
                raise

            self.waiting_consumers.pop(first.channel_name)
            opponent.waiting = False

            room = GameRoom(required_players=2)
            room.match_id = match.id
            room.connections.update((first.channel_name, second.channel_name))
            room.player_sides = {
                first.channel_name: "left",
                second.channel_name: "right",
            }

            room.senders = {
                first.channel_name: opponent.send_json,
                second.channel_name: self.send_json,
            }

            opponent.room = room
            opponent.side = "left"
            self.room = room
            self.side = "right"

            left_message: MatchedMessage = {
                "type": "matched",
                "side": "left",
            }
            right_message: MatchedMessage = {
                "type": "matched",
                "side": "right",
            }

            try:
                await opponent.send_json(left_message)
            except OSError:
                await self.cancel_pairing(room, opponent, self, second)
                return

            try:
                await self.send_json(right_message)
            except OSError:
                await self.cancel_pairing(room, self, opponent, first)
                return

            room.online_user_ids = (first.user.id, second.user.id)
            self.active_user_ids.update(room.online_user_ids)
            room.start(self.broadcast)

    async def register_waiting(self) -> None:
        self.waiting = True
        self.waiting_consumers[self.channel_name] = self
        await self.send_queue_response({"type": "waiting"})

    async def send_queue_response(self, message: WaitingMessage | ErrorMessage) -> None:
        try:
            await self.send_json(message)
        except OSError:
            if self.waiting:
                self.leave_queue()

    def leave_queue(self) -> None:
        self.matchmaking.leave(self.channel_name)
        self.waiting_consumers.pop(self.channel_name, None)
        self.waiting = False

    async def cancel_pairing(
        self,
        room: GameRoom,
        disconnected: "GameConsumer",
        remaining: "GameConsumer",
        survivor: WaitingPlayer,
    ) -> None:
        """Cancel a failed pairing while holding the matchmaking lock."""

        room.finished = True
        room.engine.game_over = True

        if room.match_id is not None:
            await database_sync_to_async(cancel_match)(room.match_id)

        room.connections.clear()
        room.senders.clear()
        room.player_sides.clear()

        disconnected.room = GameRoom()
        disconnected.side = None
        disconnected.waiting = False

        remaining.room = GameRoom()
        remaining.side = None
        self.matchmaking.join(survivor)
        await remaining.register_waiting()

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
        self.room.senders[self.channel_name] = self.send_json
        self.room.start(self.broadcast)

    async def broadcast(self, state: GameState) -> None:
        message: StateMessage = {
            "type": "state",
            "state": state,
        }

        if self.side is not None:
            message["state_seq"] = self.room.next_state_seq
            message["input_ack"] = self.room.input_ack.copy()
            self.room.next_state_seq += 1

        for sender in tuple(self.room.senders.values()):
            try:
                await sender(message)
            except OSError:
                # The client connection is already closed.
                continue

        winner = state["winner"]

        if state["game_over"] and winner is not None:
            await self.finish_room(winner, "win", notify=True)

    async def finish_room(
        self,
        winner: Player,
        reason: EndReason,
        notify: bool,
    ) -> None:
        room = self.room
        async with room.finish_lock:
            match_id = room.match_id
            if room.finished or match_id is None:
                return

            if room.pending_result is None:
                state = room.engine.get_state()
                if state["game_over"] and state["winner"] is not None:
                    winner = state["winner"]
                    reason = "win"

                # Keep the same result if a later leave or disconnect retries the save.
                room.pending_result = {
                    "type": "end",
                    "winner": winner,
                    "score": state["score"],
                    "reason": reason,
                }

            result = room.pending_result
            score = result["score"]
            end_reason = Match.EndReason.SCORE
            winner_slot = None
            if result["reason"] == "forfeit":
                end_reason = Match.EndReason.FORFEIT
                winner_slot = 1 if result["winner"] == "left" else 2

            message: EndMessage | ErrorMessage = result
            try:
                await database_sync_to_async(finish_match)(
                    match_id,
                    score1=score["left"],
                    score2=score["right"],
                    end_reason=end_reason,
                    winner_slot=winner_slot,
                )
            except Exception:
                logger.exception("Could not save result for match %s", match_id)
                message = {"type": "error", "code": "match_save_failed"}
            finally:
                if room.online_user_ids:
                    async with self.matchmaking_lock:
                        self.active_user_ids.difference_update(room.online_user_ids)
                        room.online_user_ids = ()

            if message["type"] == "end":
                room.engine.game_over = True
                room.finished = True
                await room.stop()

            recipients = tuple(room.senders.items())
            if room.finished:
                room.senders.clear()
                room.connections.clear()
                room.pending_result = None

            for channel_name, sender in recipients:
                if not notify and channel_name == self.channel_name:
                    continue

                try:
                    await sender(message)
                except OSError:
                    # The client connection is already closed.
                    continue

    async def leave_room(self, notify: bool) -> None:
        async with self.matchmaking_lock:
            if self.waiting:
                self.leave_queue()
                return

            if not notify:
                self.room.connections.discard(self.channel_name)
                self.room.senders.pop(self.channel_name, None)

            if self.room.match_id is None:
                return

        opponent: Player = "left" if self.side == "right" else "right"
        await self.finish_room(opponent, "forfeit", notify)

    async def disconnect(self, close_code: int) -> None:
        if not hasattr(self, "room"):
            return

        try:
            await self.leave_room(notify=False)
        finally:
            await self.room.stop()
