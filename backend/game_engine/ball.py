class Ball:
    def __init__(self) -> None:
        self.x = 100
        self.y = 100
        self.vx = 5
        self.vy = 5
        self.radius = 10

    def move(self) -> None:
        self.x += self.vx
        self.y += self.vy

    def bounce_x(self) -> None:
        self.vx *= -1

    def bounce_y(self) -> None:
        self.vy *= -1

    def reset(self) -> None:
        self.x = 30
        self.y = 250
        self.vx = 5
        self.vy = 0
