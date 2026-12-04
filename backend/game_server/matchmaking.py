from collections import deque
from dataclasses import dataclass

from users.models import User


@dataclass(frozen=True)
class WaitingPlayer:
    user: User
    channel_name: str


class MatchmakingQueue:
    """Pair registered players in first-come, first-served order."""

    def __init__(self) -> None:
        self._waiting: deque[WaitingPlayer] = deque()

    def join(
        self,
        player: WaitingPlayer,
    ) -> tuple[WaitingPlayer, WaitingPlayer] | None:
        """Queue a player or pair them with the oldest waiting player."""

        if any(
            waiting.channel_name == player.channel_name or waiting.user.pk == player.user.pk
            for waiting in self._waiting
        ):
            return None

        if self._waiting:
            opponent = self._waiting.popleft()
            return opponent, player

        self._waiting.append(player)
        return None

    def leave(self, channel_name: str) -> None:
        """Remove a disconnected or withdrawn player."""

        self._waiting = deque(
            player for player in self._waiting if player.channel_name != channel_name
        )

    def __len__(self) -> int:
        return len(self._waiting)
