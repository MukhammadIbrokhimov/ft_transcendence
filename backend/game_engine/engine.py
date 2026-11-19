from .ball import Ball
from .collision import ball_hits_paddle, check_wall_collision
from .paddle import Paddle
from .score import Score


class GameEngine:
    def __init__(self) -> None:
        self.width = 800
        self.height = 600

        # Andere Klassen erstellen
        self.ball = Ball()
        self.left_paddle = Paddle(x=30)
        self.right_paddle = Paddle(x=755)
        self.score = Score()

        self.game_over = False

    def update(self, left_input: int = 0, right_input: int = 0) -> None:
        if self.game_over:
            return

        # 1. Schläger bewegen
        self.left_paddle.move(left_input)
        self.right_paddle.move(right_input)

        # 2. Ball bewegen
        self.ball.move()

        # 3. Wandkollision
        check_wall_collision(self.ball, self.height)

        # 4. Linke Schlägerkollision
        if self.ball.vx < 0 and ball_hits_paddle(self.ball, self.left_paddle):
            self.ball.x = self.left_paddle.x + self.left_paddle.width + self.ball.radius
            self.ball.bounce_x()

        # 5. Rechte Schlägerkollision
        if self.ball.vx > 0 and ball_hits_paddle(self.ball, self.right_paddle):
            self.ball.x = self.right_paddle.x - self.ball.radius
            self.ball.bounce_x()

        # 6. Punkte überprüfen
        if self.ball.x + self.ball.radius < 0:
            self.score.add_point("right")
            self.ball.reset()
            self.left_paddle.reset(x=30)

        elif self.ball.x - self.ball.radius > self.width:
            self.score.add_point("left")
            self.ball.reset()
            self.right_paddle.reset(x=755)

        # 7. Gewinner überprüfen
        if self.score.get_winner() is not None:
            self.game_over = True

    def get_state(self) -> dict[str, object]:
        return {
            "ball": {
                "x": self.ball.x,
                "y": self.ball.y,
            },
            "left_paddle": {
                "x": self.left_paddle.x,
                "y": self.left_paddle.y,
            },
            "right_paddle": {
                "x": self.right_paddle.x,
                "y": self.right_paddle.y,
            },
            "score": {
                "left": self.score.left,
                "right": self.score.right,
            },
            "winner": self.score.get_winner(),
            "game_over": self.game_over,
        }
