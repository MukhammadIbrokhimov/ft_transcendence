import { useTranslation } from "react-i18next";
import type { GameState } from "../game/interpolation";
import { useOnlinePong } from "../game/useOnlinePong";

const buttonClassName =
  "rounded border border-border bg-primary px-4 py-2 font-semibold text-background disabled:opacity-60";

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

  const canLeave = ["connecting", "waiting", "playing", "paused", "localPlaying"].includes(
    status.type,
  );

  const score =
    status.type === "finished" || status.type === "localFinished" ? status.score : gameState?.score;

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
      statusText = t("pages.game.match_save_failed");
      break;

    case "finished":
      statusText = t(status.won ? "pages.game.won" : "pages.game.lost");
      break;

    case "localPlaying":
      statusText = t(
        status.opponent === "ai" ? "pages.game.leftControls" : "pages.game.localControls",
      );
      break;

    case "localFinished":
      statusText = t("pages.game.localFinished");
      break;
  }

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-4 py-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">{t("pages.game.title")}</h1>

        {status.type === "saveFailed" ? (
          <button className={buttonClassName} onClick={retrySave} type="button">
            {t("pages.game.retrySave")}
          </button>
        ) : status.type === "saving" ? (
          <button className={buttonClassName} disabled type="button">
            {t("pages.game.saving")}
          </button>
        ) : canLeave ? (
          <button className={buttonClassName} onClick={leave} type="button">
            {t("pages.game.leave")}
          </button>
        ) : status.type !== "reconnecting" ? (
          <div className="flex flex-wrap gap-2">
            <button className={buttonClassName} onClick={() => join("local")} type="button">
              {t("pages.game.local")}
            </button>
            <button className={buttonClassName} onClick={() => join("ai")} type="button">
              {t("pages.game.ai")}
            </button>
            <button className={buttonClassName} onClick={() => join("online")} type="button">
              {t("pages.game.join")}
            </button>
          </div>
        ) : null}
      </div>

      <p className="text-text-muted" role="status">
        {statusText}
      </p>

      {score && (
        <p className="text-center text-xl font-bold tabular-nums" dir="ltr">
          {score.left} – {score.right}
        </p>
      )}

      {(status.type === "playing" ||
        status.type === "localPlaying" ||
        status.type === "paused" ||
        gameState !== undefined) && <GameBoard state={gameState} label={t("pages.game.title")} />}
    </div>
  );
};

export default GamePage;
