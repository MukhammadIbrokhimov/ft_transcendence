import asyncio
import json
import logging
from contextlib import suppress

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from game_engine.settings import DEFAULT_SETTINGS, GameSettings, parse_game_settings
from game_engine.state import GameState, Player
from users.models import Match, MatchPlayer, User
from users.services import (
    MatchParticipant,
    cancel_match,
    create_match,
    finish_match,
    forfeit_no_show,
)
from users.tournaments import begin_match, player_slot

from .matchmaking import MatchmakingQueue, WaitingPlayer
from .messages import (
    MAX_INPUT_SEQ,
    EndMessage,
    EndReason,
    ErrorMessage,
    MatchedMessage,
    PausedMessage,
    ResumedMessage,
    ResumeError,
    StateMessage,
    WaitingMessage,
)
from .room import GameRoom

logger = logging.getLogger(__name__)
RECONNECT_WINDOW_SECONDS = 15
TOURNAMENT_NO_SHOW_SECONDS = 120


def opponent_of(side: Player) -> Player:
    return "right" if side == "left" else "left"


class GameConsumer(AsyncJsonWebsocketConsumer):
    matchmaking = MatchmakingQueue()
    matchmaking_lock = asyncio.Lock()
    waiting_consumers: dict[str, "GameConsumer"] = {}
    active_user_ids: set[int] = set()
    online_rooms: dict[int, GameRoom] = {}
    tournament_waiting: dict[int, tuple["GameConsumer", Player]] = {}

    async def connect(self) -> None:
        if not self.scope["user"].is_authenticated:
            await self.close()
            return

        self.room = GameRoom()
        self.waiting = False
        self.side: Player | None = None
        self.waiting_match_id: int | None = None
        self.no_show_task: asyncio.Task[None] | None = None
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
            if mode not in ("local", "online", "ai", "tournament") or (
                mode in ("local", "ai") and self.waiting
            ):
                return
            try:
                settings = parse_game_settings(content.get("settings", {}))
            except ValueError:
                async with self.matchmaking_lock:
                    await self.send_queue_response({"type": "error", "code": "invalid_settings"})
                return

            if mode == "tournament":
                await self.join_tournament_match(content.get("match_id"))
            elif mode == "online":
                if self.waiting_match_id is None:
                    await self.join_online(settings)
            else:
                await self.join_room(settings, versus_ai=mode == "ai")

        elif message_type == "leave":
            await self.leave_room(notify=True)

        elif message_type == "resume":
            error = await self.resume_online(content.get("match_id"))
            if error is not None:
                with suppress(OSError):
                    await self.send_json({"type": "error", "code": error})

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
                self.room.set_local_inputs(left, right)
            else:
                input_seq: int | None = None
                if "input_seq" in content:
                    seq = content["input_seq"]
                    if type(seq) is not int or not 0 <= seq <= MAX_INPUT_SEQ:
                        return
                    input_seq = seq

                direction = left if self.side == "left" else right
                self.room.set_player_input(self.channel_name, direction, input_seq)

    async def join_online(self, settings: GameSettings = DEFAULT_SETTINGS) -> None:
        async with self.matchmaking_lock:
            user = self.scope["user"]

            if not isinstance(user, User) or not user.is_active:
                return

            if user.id in self.active_user_ids:
                await self.send_queue_response({"type": "error", "code": "already_in_match"})
                return

            if self.room.match_id is not None or self.room.finished:
                return

            player = WaitingPlayer(user=user, channel_name=self.channel_name, settings=settings)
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

            room = GameRoom(required_players=2, settings=first.settings)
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
                "match_id": match.id,
            }
            right_message: MatchedMessage = {
                "type": "matched",
                "side": "right",
                "match_id": match.id,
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
            self.online_rooms[match.id] = room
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
        if self.waiting_match_id is not None:
            self.tournament_waiting.pop(self.waiting_match_id, None)
            self.waiting_match_id = None
            task = self.no_show_task
            if task is not None and task is not asyncio.current_task():
                task.cancel()
            self.no_show_task = None
        self.waiting = False

    async def join_tournament_match(self, match_id: object) -> None:
        async with self.matchmaking_lock:
            user = self.scope["user"]

            if not isinstance(user, User) or not user.is_active:
                return

            if self.room.finished:
                await self.send_queue_response({"type": "error", "code": "socket_used"})
                return

            if self.waiting:
                await self.send_queue_response({"type": "error", "code": "already_queued"})
                return

            if self.room.match_id is not None:
                await self.send_queue_response({"type": "error", "code": "already_in_match"})
                return

            if user.id in self.active_user_ids:
                await self.send_queue_response({"type": "error", "code": "already_in_match"})
                return

            try:
                if type(match_id) is not int:
                    raise ValueError("Cannot join this match")
                slot = await database_sync_to_async(player_slot)(match_id, user)
            except ValueError:
                await self.send_queue_response({"type": "error", "code": "cannot_join"})
                return

            side: Player = "left" if slot == 1 else "right"
            waiting = self.tournament_waiting.get(match_id)

            # The waiting opponent started another game in a different tab meanwhile.
            if waiting is not None and waiting[0].scope["user"].id in self.active_user_ids:
                stale = waiting[0]
                stale.leave_queue()
                await stale.send_queue_response({"type": "error", "code": "already_in_match"})
                waiting = None

            if waiting is None:
                self.waiting = True
                self.waiting_match_id = match_id
                self.tournament_waiting[match_id] = (self, side)
                self.no_show_task = asyncio.create_task(self.forfeit_if_no_show(match_id, side))
                await self.send_queue_response({"type": "waiting"})
                return

            opponent, opponent_side = waiting
            if opponent_side == side:
                await self.send_queue_response({"type": "error", "code": "already_queued"})
                return

            await self.start_tournament_room(match_id, opponent, side)

    async def forfeit_if_no_show(self, match_id: int, side: Player) -> None:
        """Give the match to this player if opponent doesn`t join in time."""
        await asyncio.sleep(TOURNAMENT_NO_SHOW_SECONDS)
        async with self.matchmaking_lock:
            if self.tournament_waiting.get(match_id) != (self, side):
                return
            self.leave_queue()
            try:
                winner_slot = 1 if side == "left" else 2
                await database_sync_to_async(forfeit_no_show)(match_id, winner_slot)
            except Exception:
                logger.exception("Could not forfeit no-show match %s", match_id)
                with suppress(OSError):
                    await self.send_json({"type": "error", "code": "match_save_failed"})
                return

        message: EndMessage = {
            "type": "end",
            "winner": side,
            "score": {"left": 0, "right": 0},
            "reason": "forfeit",
        }
        with suppress(OSError):
            await self.send_json(message)

    async def start_tournament_room(
        self, match_id: int, opponent: "GameConsumer", side: Player
    ) -> None:
        """Start a tournament match while holding the matchmaking lock."""
        opponent.leave_queue()

        try:
            await database_sync_to_async(begin_match)(match_id)
        except ValueError:
            for consumer in (self, opponent):
                with suppress(OSError):
                    await consumer.send_json({"type": "error", "code": "cannot_join"})
        except Exception:
            logger.exception("Could not start tournament match %s", match_id)
            for consumer in (self, opponent):
                with suppress(OSError):
                    await consumer.send_json({"type": "error", "code": "match_save_failed"})
            return

        left, right = (self, opponent) if side == "left" else (opponent, self)
        room = GameRoom(required_players=2)
        room.match_id = match_id
        room.connections.update((left.channel_name, right.channel_name))
        room.player_sides = {left.channel_name: "left", right.channel_name: "right"}
        room.senders = {left.channel_name: left.send_json, right.channel_name: right.send_json}
        left.room, left.side = room, "left"
        right.room, right.side = room, "right"

        room.online_user_ids = (left.scope["user"].id, right.scope["user"].id)
        self.active_user_ids.update(room.online_user_ids)
        self.online_rooms[match_id] = room
        await self.drop_online_queue_tabs(room.online_user_ids)

        players: tuple[tuple[GameConsumer, Player], ...] = ((left, "left"), (right, "right"))
        for consumer, consumer_side in players:
            message: MatchedMessage = {
                "type": "matched",
                "side": consumer_side,
                "match_id": match_id,
            }
            with suppress(OSError):
                await consumer.send_json(message)

        room.start(self.broadcast)

    async def drop_online_queue_tabs(self, user_ids: tuple[int, int]) -> None:
        """Take other tabs of these players out of the online queue (holding the lock)."""
        for consumer in list(self.waiting_consumers.values()):
            if consumer.scope["user"].id in user_ids:
                consumer.leave_queue()
                await consumer.send_queue_response({"type": "error", "code": "already_in_match"})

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

    async def join_room(
        self, settings: GameSettings = DEFAULT_SETTINGS, *, versus_ai: bool = False
    ) -> None:
        if self.room.match_id is not None or self.room.finished:
            return

        user = self.scope["user"]

        if not isinstance(user, User):
            return

        opponent = (
            MatchParticipant(player_type=MatchPlayer.PlayerType.AI)
            if versus_ai
            else MatchParticipant(player_type=MatchPlayer.PlayerType.GUEST, guest_name="Player 2")
        )
        match = await database_sync_to_async(create_match)(
            user, opponent, play_mode=Match.PlayMode.LOCAL
        )

        self.room = GameRoom(settings=settings, versus_ai=versus_ai)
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
            if reason == "forfeit" and await self.expire_due_disconnect(room):
                return
            await self._finish_room(room, winner, reason, notify)

    async def _finish_room(
        self, room: GameRoom, winner: Player, reason: EndReason, notify: bool
    ) -> None:
        """Complete or retry a result while holding the room's finish lock."""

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
            room.cancel_reconnects()
            self.online_rooms.pop(match_id, None)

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
                self.room.remove_connection(self.channel_name)

            if self.room.match_id is None:
                return

        await self.finish_room(opponent_of(self.side or "left"), "forfeit", notify)

    def resumed_message(self, room: GameRoom, side: Player) -> ResumedMessage:
        return {"type": "resumed", "side": side, "input_ack": room.input_ack[side]}

    async def resume_online(self, match_id: object) -> ResumeError | None:
        if type(match_id) is not int:
            return "resume_unavailable"

        user = self.scope["user"]
        room = self.online_rooms.get(match_id)
        if (
            not isinstance(user, User)
            or not user.is_active
            or room is None
            or self.waiting
            or self.room.match_id is not None
        ):
            return "resume_unavailable"

        async with room.finish_lock:
            if self.online_rooms.get(match_id) is not room or user.id not in room.online_user_ids:
                return "resume_unavailable"

            side: Player = "left" if user.id == room.online_user_ids[0] else "right"
            if await self.expire_due_disconnect(room):
                return "resume_unavailable"
            if side not in room.reconnect_deadlines:
                return "resume_pending"

            peer_channel = next(iter(room.senders), None)
            message: ResumedMessage | PausedMessage = (
                self.resumed_message(room, side) if peer_channel is not None else {"type": "paused"}
            )
            try:
                await self.send_json(message)
            except OSError:
                # Keep the original deadline if the new socket closed during the handshake.
                return None

            room.cancel_reconnect(side)
            room.connections.add(self.channel_name)
            room.player_sides[self.channel_name] = side
            room.senders[self.channel_name] = self.send_json
            self.room = room
            self.side = side

            if peer_channel is not None:
                try:
                    await room.senders[peer_channel](
                        self.resumed_message(room, room.player_sides[peer_channel])
                    )
                except OSError:
                    await self._detach_online_player(room, peer_channel)
                else:
                    room.start(self.broadcast)

            return None

    async def expire_due_disconnect(self, room: GameRoom) -> bool:
        """Forfeit the first expired slot while holding the room's finish lock."""

        deadlines = room.reconnect_deadlines
        side = min(deadlines, key=deadlines.__getitem__, default=None)
        if side is None or asyncio.get_running_loop().time() < deadlines[side]:
            return False

        winner = opponent_of(side)
        await self._finish_room(room, winner, "forfeit", notify=True)
        if room.pending_result is not None and not room.connections:
            # With both sockets gone, no later leave can retry a failed save.
            await self._finish_room(room, winner, "forfeit", notify=True)
        return True

    async def wait_for_reconnect(self, room: GameRoom, side: Player, deadline: float) -> None:
        loop = asyncio.get_running_loop()
        try:
            while (remaining := deadline - loop.time()) > 0:
                await asyncio.sleep(remaining)

            async with room.finish_lock:
                if room.reconnect_deadlines.get(side) == deadline:
                    await self.expire_due_disconnect(room)
        except Exception:
            logger.exception("Could not expire reconnect for match %s", room.match_id)

    async def _detach_online_player(self, room: GameRoom, channel: str) -> None:
        """Remove a closed socket while holding the room's finish lock."""

        if channel not in room.connections:
            return
        side = room.player_sides[channel]
        room.remove_connection(channel)

        if room.pending_result is not None or room.engine.game_over:
            await self._finish_room(room, opponent_of(side), "forfeit", notify=True)
            return

        room.set_inputs(0, 0)
        deadline = asyncio.get_running_loop().time() + RECONNECT_WINDOW_SECONDS
        room.reconnect_deadlines[side] = deadline
        room.reconnect_tasks[side] = asyncio.create_task(
            self.wait_for_reconnect(room, side, deadline)
        )
        await room.stop()

        for sender in room.senders.values():
            with suppress(OSError):
                await sender({"type": "paused"})

    async def disconnect(self, close_code: int) -> None:
        if not hasattr(self, "room"):
            return

        # Matchmaking may be assigning this socket to a room while it closes.
        async with self.matchmaking_lock:
            if self.waiting:
                self.leave_queue()
                return
            room = self.room
            side = self.side

        if side is not None:
            async with room.finish_lock:
                await self._detach_online_player(room, self.channel_name)
        else:
            try:
                await self.leave_room(notify=False)
            finally:
                await room.stop()
