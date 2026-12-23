from users.models import Achievement, Match, MatchPlayer, UserAchievement


def calculate_level(wins: int) -> int:
    """Calculate the player's level from online wins."""
    return 1 + wins // 5


def unlock_achievement(user_id: int, code: str) -> None:
    """Unlock an achievement only once per player."""
    # A missing row must not roll back the match save in finish_match.
    achievement = Achievement.objects.filter(code=code).first()
    if achievement is None:
        return

    UserAchievement.objects.get_or_create(
        user_id=user_id,
        achievement=achievement,
    )


def unlock_online_achievements(user_id: int, wins: int, losses: int) -> None:
    """Unlock achievements based on online match statistics."""
    if wins >= 1:
        unlock_achievement(user_id, "first_win")

    if wins >= 10:
        unlock_achievement(user_id, "champion")

    if wins + losses >= 10:
        unlock_achievement(user_id, "dedicated")


def unlock_ai_achievements(user_id: int) -> None:
    """Unlock achievements based on wins against AI."""
    ai_wins = MatchPlayer.objects.filter(
        user_id=user_id,
        player_type=MatchPlayer.PlayerType.USER,
        is_winner=True,
        match__status=Match.Status.FINISHED,
        match__play_mode=Match.PlayMode.LOCAL,
        match__game_mode=Match.GameMode.SINGLE_PLAYER,
        match__players__player_type=MatchPlayer.PlayerType.AI,
    ).count()

    if ai_wins >= 1:
        unlock_achievement(user_id, "ai_slayer")

    if ai_wins >= 5:
        unlock_achievement(user_id, "bot_hunter")
