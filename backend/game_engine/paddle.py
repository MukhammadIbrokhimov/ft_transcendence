from .settings import DEFAULT_SETTINGS, GameSettings


class Paddle:
    def __init__(self, x: int, settings: GameSettings = DEFAULT_SETTINGS) -> None:
        self._start_x = x
        self._start_y = (settings.height - settings.paddle_height) // 2
        self._court_height = settings.height
        self.x = x
        self.y = self._start_y
        self.width = settings.paddle_width
        self.height = settings.paddle_height
        self.speed = settings.paddle_speed

    def move(self, direction: object) -> None:
        if type(direction) is not int or direction not in (-1, 0, 1):
            return

        self.y += direction * self.speed

        # Keep the paddle inside the court.
        self.y = max(0, min(self.y, self._court_height - self.height))

    def reset(self) -> None:
        self.x = self._start_x
        self.y = self._start_y
