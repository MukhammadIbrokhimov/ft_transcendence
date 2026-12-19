import { useTranslation } from "react-i18next";
import type { GameState } from "../game/interpolation";
import { useOnlinePong } from "../game/useOnlinePong";

const GameBoard = ({ state, label }: { state: GameState | undefined; label: string }) => {
  const {
    width = 800,
    height = 600,
    paddle_width = 15,
    paddle_height = 100,
    ball_radius = 10,
  } = state?.settings ?? {};
  const horizontal = (value: number) => `${(value / width) * 100}%`;
  const vertical = (value: number) => `${(value / height) * 100}%`;

  return (
    <div
      aria-label={label}
      className="relative overflow-hidden rounded border border-border bg-background"
      style={{ aspectRatio: `${width} / ${height}` }}
      dir="ltr"
      role="img"
    >
      <div className="absolute inset-y-0 left-1/2 border-l border-dashed border-border" />
      {state && (
        <>
          <div
            className="absolute rounded-sm bg-primary"
            data-testid="pong-left-paddle"
            style={{
              left: horizontal(state.left_paddle.x),
              top: vertical(state.left_paddle.y),
              width: horizontal(paddle_width),
              height: vertical(paddle_height),
            }}
          />
          <div
            className="absolute rounded-sm bg-secondary"
            data-testid="pong-right-paddle"
            style={{
              left: horizontal(state.right_paddle.x),
              top: vertical(state.right_paddle.y),
              width: horizontal(paddle_width),
              height: vertical(paddle_height),
            }}
          />
          <div
            className="absolute -translate-x-1/2 -translate-y-1/2 rounded-full bg-text"
            data-testid="pong-ball"
            style={{
              left: horizontal(state.ball.x),
              top: vertical(state.ball.y),
              width: horizontal(ball_radius * 2),
              height: vertical(ball_radius * 2),
            }}
          />
        </>
      )}
    </div>
  );
};

const GamePage = () => {
  const { t } = useTranslation();
  const { status, gameState, join, leave, retrySave } = useOnlinePong();
  const canLeave = ["connecting", "waiting", "playing", "paused"].includes(status.type);
  const score = status.type === "finished" ? status.score : gameState?.score;

  let actionLabel = t(canLeave ? "pages.game.leave" : "pages.game.join");
  let onAction = canLeave ? leave : () => join();
  let statusText = "";
  switch (status.type) {
    case "connecting":
    case "waiting":
    case "disconnected":
    case "paused":
    case "reconnecting":
    case "resumeUnavailable":
      statusText = t(`pages.game.${status.type}`);
      break;
    case "playing":
      statusText = t(`pages.game.${status.side}Controls`);
      break;
    case "error":
      statusText = t(`pages.game.${status.code}`);
      break;
    case "saveFailed":
      actionLabel = t("pages.game.retrySave");
      onAction = retrySave;
      statusText = t("pages.game.match_save_failed");
      break;
    case "saving":
      actionLabel = t("pages.game.saving");
      break;
    case "finished":
      statusText = t(status.won ? "pages.game.won" : "pages.game.lost");
      break;
  }

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4 py-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">{t("pages.game.title")}</h1>
        {status.type !== "reconnecting" && (
          <button
            className="rounded border border-border bg-primary px-4 py-2 font-semibold text-background disabled:opacity-60"
            disabled={status.type === "saving"}
            onClick={onAction}
            type="button"
          >
            {actionLabel}
          </button>
        )}
      </div>
      <p className="text-text-muted" role="status">
        {statusText}
      </p>
      {score && (
        <p className="text-center text-xl font-bold tabular-nums" dir="ltr">
          {score.left} – {score.right}
        </p>
      )}
      {(status.type === "playing" || status.type === "paused" || gameState) && (
        <GameBoard state={gameState} label={t("pages.game.title")} />
      )}
    </div>
  );
};

export default GamePage;
