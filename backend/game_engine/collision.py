from .ball import Ball
from .paddle import Paddle


def ball_hits_paddle(ball: Ball, paddle: Paddle) -> bool:
    closest_x = max(paddle.x, min(ball.x, paddle.x + paddle.width))
    closest_y = max(paddle.y, min(ball.y, paddle.y + paddle.height))

    dx = ball.x - closest_x
    dy = ball.y - closest_y

    return dx * dx + dy * dy <= ball.radius**2


def check_wall_collision(ball: Ball, height: int) -> None:
    if ball.y - ball.radius <= 0 and ball.vy < 0:
        ball.y = ball.radius
        ball.bounce_y()

    elif ball.y + ball.radius >= height and ball.vy > 0:
        ball.y = height - ball.radius
        ball.bounce_y()
