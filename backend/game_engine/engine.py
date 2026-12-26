from .ball import Ball
from .collision import check_paddle_collision, check_wall_collision
from .paddle import Paddle
from .score import Score
from .settings import DEFAULT_SETTINGS, GameSettings
from .state import GameState


class GameEngine:
    def __init__(self, settings: GameSettings = DEFAULT_SETTINGS) -> None:
        self.settings = settings
        self.width = settings.width
        self.height = settings.height

        self.ball = Ball(settings)
        self.left_paddle = Paddle(x=settings.paddle_inset, settings=settings)
        self.right_paddle = Paddle(
            x=self.width - settings.paddle_inset - settings.paddle_width,
            settings=settings,
        )
        self.score = Score()

        self.game_over = False

    def update(self, left_input: int = 0, right_input: int = 0) -> None:
        if self.game_over:
            return

        # 1. paddle move
        previous_left_y, previous_right_y = self.left_paddle.y, self.right_paddle.y
        self.left_paddle.move(left_input)
        self.right_paddle.move(right_input)

        # 2. ball move
        previous_x, previous_y = self.ball.x, self.ball.y
        self.ball.move()

        # 3. check wall collision
        check_wall_collision(self.ball, self.height)

        # 4. check paddle collisions
        check_paddle_collision(
            self.ball, self.left_paddle, previous_x, previous_y, previous_left_y, front_direction=1
        )
        check_paddle_collision(
            self.ball,
            self.right_paddle,
            previous_x,
            previous_y,
            previous_right_y,
            front_direction=-1,
        )

        # 5. check point scoring
        if self.ball.x + self.ball.radius < 0:
            self.score.add_point("right")
            self.ball.reset(self.width / 2, self.height / 2, direction=-1)
            self.left_paddle.reset()

        elif self.ball.x - self.ball.radius > self.width:
            self.score.add_point("left")
            self.ball.reset(self.width / 2, self.height / 2, direction=1)
            self.right_paddle.reset()

        # 6. check for winner
        if self.score.get_winner() is not None:
            self.game_over = True

    def get_state(self) -> GameState:
        return {
            "settings": self.settings.to_state(),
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
