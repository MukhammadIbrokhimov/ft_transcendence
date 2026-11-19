class Paddle:
    def __init__(self, x: int) -> None:
        self.x = x
        self.y = 250
        self.width = 15
        self.height = 100
        self.speed = 7

    def move(self, direction: int) -> None:
        self.y += direction * self.speed

        # Schläger bleibt im Spielfeld
        self.y = max(0, min(self.y, 600 - self.height))

    def reset(self, x: int) -> None:
        self.x = x
        self.y = 250
