from .ball import Ball
from .collision import ball_hits_paddle, bounce_off_paddle, check_wall_collision
from .paddle import Paddle
from .score import Score


class GameEngine:
    def __init__(self) -> None:
        self.width = 800
        self.height = 600

        self.ball = Ball()
        self.left_paddle = Paddle(x=30)
        self.right_paddle = Paddle(x=755)
        self.score = Score()

        self.game_over = False

    def update(self, left_input: int = 0, right_input: int = 0) -> None:
        if self.game_over:
            return

        # 1. paddle move
        self.left_paddle.move(left_input)
        self.right_paddle.move(right_input)

        # 2. ball move
        self.ball.move()

        # 3. check wall collision
        check_wall_collision(self.ball, self.height)

        # 4. check paddle collisions
        if self.ball.vx < 0 and ball_hits_paddle(self.ball, self.left_paddle):
            self.ball.x = self.left_paddle.x + self.left_paddle.width + self.ball.radius
            bounce_off_paddle(self.ball, self.left_paddle)

        elif self.ball.vx > 0 and ball_hits_paddle(self.ball, self.right_paddle):
            self.ball.x = self.right_paddle.x - self.ball.radius
            bounce_off_paddle(self.ball, self.right_paddle)

        # 5. check point scoring
        if self.ball.x + self.ball.radius < 0:
            self.score.add_point("right")
            self.ball.reset(self.width / 2, self.height / 2, direction=-1)
            self.left_paddle.reset(x=30)

        elif self.ball.x - self.ball.radius > self.width:
            self.score.add_point("left")
            self.ball.reset(self.width / 2, self.height / 2, direction=1)
            self.right_paddle.reset(x=755)

        # 6. check for winner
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
