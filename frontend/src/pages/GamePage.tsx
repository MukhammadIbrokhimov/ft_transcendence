import { useTranslation } from "react-i18next";
import type { GameState } from "../game/interpolation";
import { useOnlinePong } from "../game/useOnlinePong";

const width = 800;
const height = 600;
const horizontal = (value: number) => `${(value / width) * 100}%`;
const vertical = (value: number) => `${(value / height) * 100}%`;

const GameBoard = ({ state, label }: { state: GameState | undefined; label: string }) => (
  <div
    aria-label={label}
    className="relative aspect-[4/3] overflow-hidden rounded border border-border bg-background"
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
            width: horizontal(15),
            height: vertical(100),
          }}
        />
        <div
          className="absolute rounded-sm bg-secondary"
          data-testid="pong-right-paddle"
          style={{
            left: horizontal(state.right_paddle.x),
            top: vertical(state.right_paddle.y),
            width: horizontal(15),
            height: vertical(100),
          }}
        />
        <div
          className="absolute -translate-x-1/2 -translate-y-1/2 rounded-full bg-text"
          data-testid="pong-ball"
          style={{
            left: horizontal(state.ball.x),
            top: vertical(state.ball.y),
            width: horizontal(20),
            height: vertical(20),
          }}
        />
      </>
    )}
  </div>
);

const GamePage = () => {
  const { t } = useTranslation();
  const { status, gameState, join, leave, retrySave } = useOnlinePong();

  const canLeave = ["connecting", "waiting", "playing", "localPlaying"].includes(status.type);
  const score =
    status.type === "finished" || status.type === "localFinished" ? status.score : gameState?.score;
  let statusText = "";

  switch (status.type) {
    case "connecting":
    case "waiting":
    case "disconnected":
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

    case "saving":
      statusText = t("pages.game.saving");
      break;

    case "finished":
      statusText = t(status.won ? "pages.game.won" : "pages.game.lost");
      break;

    case "localPlaying":
      statusText = t("pages.game.localControls");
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
          <button
            className="rounded border border-border bg-primary px-4 py-2 font-semibold text-background"
            onClick={retrySave}
            type="button"
          >
            {t("pages.game.retrySave")}
          </button>
        ) : status.type === "saving" ? (
          <button
            className="rounded border border-border bg-primary px-4 py-2 font-semibold text-background"
            disabled
            type="button"
          >
            {t("pages.game.saving")}
          </button>
        ) : canLeave ? (
          <button
            className="rounded border border-border bg-primary px-4 py-2 font-semibold text-background"
            onClick={leave}
            type="button"
          >
            {t("pages.game.leave")}
          </button>
        ) : (
          <div className="flex flex-wrap gap-2">
            <button
              className="rounded border border-border bg-primary px-4 py-2 font-semibold text-background"
              onClick={() => join("local")}
              type="button"
            >
              {t("pages.game.local")}
            </button>
            <button
              className="rounded border border-border bg-primary px-4 py-2 font-semibold text-background"
              onClick={() => join("online")}
              type="button"
            >
              {t("pages.game.join")}
            </button>
          </div>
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

      {(status.type === "playing" || status.type === "localPlaying" || gameState) && (
        <GameBoard state={gameState} label={t("pages.game.title")} />
      )}
    </div>
  );
};

export default GamePage;
