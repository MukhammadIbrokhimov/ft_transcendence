from .state import Player


class Score:
    def __init__(self) -> None:
        self.left = 0
        self.right = 0

    def add_point(self, player: str) -> None:
        if player == "left":
            self.left += 1
        elif player == "right":
            self.right += 1
        else:
            raise ValueError("Unknown player")

    def get_winner(self) -> Player | None:
        if self.left >= 5:
            return "left"
        if self.right >= 5:
            return "right"
        return None
