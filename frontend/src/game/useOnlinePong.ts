import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import { GameStateBuffer } from "./interpolation";
import type { GameCustomization, GameSnapshot, GameState, PlayerSide } from "./interpolation";

type JoinError = "already_queued" | "already_in_match" | "invalid_settings";
type GameMode = "local" | "online" | "ai";

type SocketRequest =
  | { type: "join"; mode: GameMode; settings?: GameCustomization }
  | { type: "resume"; match_id: number };

type MatchStatus =
  | {
      type:
        | "idle"
        | "connecting"
        | "waiting"
        | "disconnected"
        | "paused"
        | "reconnecting"
        | "resumeUnavailable"
        | "saving"
        | "saveFailed";
    }
  | { type: "playing"; side: PlayerSide }
  | { type: "localPlaying"; opponent: "human" | "ai" }
  | { type: "error"; code: JoinError }
  | { type: "finished"; score: GameState["score"]; won: boolean }
  | { type: "localFinished"; score: GameState["score"] };

type ServerMessage =
  | { type: "waiting" }
  | { type: "matched"; side: PlayerSide; match_id: number }
  | { type: "paused" }
  | { type: "resumed"; side: PlayerSide; input_ack: number | null }
  | {
      type: "error";
      code: JoinError | "match_save_failed" | "resume_pending" | "resume_unavailable";
    }
  | { type: "end"; winner: PlayerSide; score: GameState["score"] }
  | GameSnapshot
  | {
      type: "state";
      state: GameState;
      state_seq?: number;
      input_ack?: GameSnapshot["input_ack"];
    };

const upKeys = ["arrowup", "w"];
const downKeys = ["arrowdown", "s"];
const reconnectWindow = 15_000;
const reconnectDelay = 500;
const reconnectAttemptTimeout = 2_000;
const matchStorageKey = "pong.activeMatch";

type StoredMatch = { id: number; side: PlayerSide; reconnectUntil?: number };

const readStoredMatch = (): StoredMatch | null => {
  try {
    const saved = JSON.parse(
      window.sessionStorage.getItem(matchStorageKey) ?? "null",
    ) as StoredMatch | null;

    if (
      saved &&
      Number.isSafeInteger(saved.id) &&
      saved.id > 0 &&
      (saved.side === "left" || saved.side === "right") &&
      (saved.reconnectUntil === undefined || Number.isFinite(saved.reconnectUntil))
    ) {
      return saved;
    }
  } catch {
    return null;
  }

  return null;
};

const watchInput = (
  socket: WebSocket,
  side: PlayerSide,
  nextSequence: () => number | undefined,
) => {
  const pressed = new Map<string, -1 | 1>();
  let direction: number | undefined;

  const sendDirection = () => {
    const directions = [...pressed.values()];
    const nextDirection = Number(directions.includes(1)) - Number(directions.includes(-1));

    if (nextDirection === direction || socket.readyState !== WebSocket.OPEN) {
      return;
    }

    const sequence = nextSequence();
    if (sequence === undefined) return;

    direction = nextDirection;

    socket.send(
      JSON.stringify({
        type: "input",
        left: side === "left" ? direction : 0,
        right: side === "right" ? direction : 0,
        input_seq: sequence,
      }),
    );
  };

  const handleKey = (event: KeyboardEvent) => {
    const target = event.target;
    const isEditing =
      target instanceof HTMLElement &&
      (target.isContentEditable || target.closest("input, textarea, select") !== null);
    const hasModifier = event.altKey || event.ctrlKey || event.metaKey || event.shiftKey;
    const key = event.key.toLowerCase();
    const keyId = event.code || key;

    if (event.type === "keydown") {
      const up = upKeys.includes(key);
      const down = downKeys.includes(key);

      if (isEditing || hasModifier || (!up && !down)) return;

      pressed.set(keyId, down ? 1 : -1);
    } else if (!pressed.delete(keyId)) {
      return;
    }

    // Release a game key even if focus or modifiers changed while it was held.
    if (!isEditing && !hasModifier) event.preventDefault();
    sendDirection();
  };

  const handleBlur = () => {
    pressed.clear();
    sendDirection();
  };

  window.addEventListener("keydown", handleKey);
  window.addEventListener("keyup", handleKey);
  window.addEventListener("blur", handleBlur);
  sendDirection();

  return () => {
    window.removeEventListener("keydown", handleKey);
    window.removeEventListener("keyup", handleKey);
    window.removeEventListener("blur", handleBlur);
  };
};

const watchLocalInput = (socket: WebSocket) => {
  const pressed = new Set<string>();
  let left: -1 | 0 | 1 = 0;
  let right: -1 | 0 | 1 = 0;

  const getDirection = (up: boolean, down: boolean): -1 | 0 | 1 => {
    return (Number(down) - Number(up)) as -1 | 0 | 1;
  };

  const sendInput = () => {
    const nextLeft = getDirection(pressed.has("KeyW"), pressed.has("KeyS"));
    const nextRight = getDirection(pressed.has("ArrowUp"), pressed.has("ArrowDown"));

    if (nextLeft === left && nextRight === right) return;
    if (socket.readyState !== WebSocket.OPEN) return;

    left = nextLeft;
    right = nextRight;

    socket.send(
      JSON.stringify({
        type: "input",
        left,
        right,
      }),
    );
  };

  const handleKey = (event: KeyboardEvent) => {
    const target = event.target;
    const isEditing =
      target instanceof HTMLElement &&
      (target.isContentEditable || target.closest("input, textarea, select") !== null);
    const hasModifier = event.altKey || event.ctrlKey || event.metaKey || event.shiftKey;

    const supportedKeys = ["KeyW", "KeyS", "ArrowUp", "ArrowDown"];

    if (event.type === "keydown") {
      if (isEditing || hasModifier || !supportedKeys.includes(event.code)) {
        return;
      }

      pressed.add(event.code);
    } else if (!pressed.delete(event.code)) {
      return;
    }

    // Release a game key even if focus or modifiers changed while it was held.
    if (!isEditing && !hasModifier) event.preventDefault();
    sendInput();
  };

  const handleBlur = () => {
    pressed.clear();
    sendInput();
  };

  window.addEventListener("keydown", handleKey);
  window.addEventListener("keyup", handleKey);
  window.addEventListener("blur", handleBlur);

  return () => {
    window.removeEventListener("keydown", handleKey);
    window.removeEventListener("keyup", handleKey);
    window.removeEventListener("blur", handleBlur);
  };
};

const parseMessage = (data: unknown): ServerMessage | undefined => {
  if (typeof data !== "string") return;

  try {
    const message = JSON.parse(data) as ServerMessage | null;
    if (message && typeof message === "object") return message;
  } catch {
    return;
  }
};

export const useOnlinePong = () => {
  const [initialMatch] = useState(readStoredMatch);
  const [status, setStatus] = useState<MatchStatus>({
    type: initialMatch ? "reconnecting" : "idle",
  });
  const [gameState, setGameState] = useState<GameState>();

  const connection = useRef<WebSocket | null>(null);
  const buffer = useRef<GameStateBuffer | null>(null);
  const inputSequence = useRef(0);
  const localStateSequence = useRef(0);
  const match = useRef<StoredMatch | null>(initialMatch);
  const reconnect = useRef<{
    deadlineTimer: number;
    attemptTimer?: number;
  } | null>(null);

  const rememberMatch = (value: StoredMatch | null) => {
    match.current = value;

    try {
      if (value) {
        window.sessionStorage.setItem(matchStorageKey, JSON.stringify(value));
      } else {
        window.sessionStorage.removeItem(matchStorageKey);
      }
    } catch {
      // Reconnection in the current page can still work when storage is disabled.
    }
  };

  const stopReconnecting = useCallback(() => {
    const recovery = reconnect.current;
    reconnect.current = null;

    if (recovery) {
      window.clearTimeout(recovery.deadlineTimer);
      window.clearTimeout(recovery.attemptTimer);
    }
  }, []);

  const closeConnection = useCallback((notify = false) => {
    const socket = connection.current;
    connection.current = null;

    if (notify && socket?.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: "leave" }));
    }

    socket?.close();
  }, []);

  useEffect(() => {
    const socket = connection.current;
    const matchBuffer = buffer.current;

    if ((status.type !== "playing" && status.type !== "localPlaying") || !socket || !matchBuffer) {
      return;
    }

    const stopInput =
      status.type === "localPlaying" && status.opponent === "human"
        ? watchLocalInput(socket)
        : watchInput(socket, status.type === "playing" ? status.side : "left", () => {
            if (connection.current !== socket || buffer.current !== matchBuffer) {
              return;
            }

            return inputSequence.current++;
          });

    let frame: number;

    const renderFrame = (now: number) => {
      if (buffer.current === matchBuffer) {
        const state = matchBuffer.sample(now);
        if (state) setGameState(state);
      }

      frame = requestAnimationFrame(renderFrame);
    };

    frame = requestAnimationFrame(renderFrame);

    return () => {
      stopInput();
      cancelAnimationFrame(frame);
    };
  }, [status]);

  function resumeUnavailable() {
    stopReconnecting();
    closeConnection();
    rememberMatch(null);
    buffer.current = null;
    setGameState(undefined);
    setStatus({ type: "resumeUnavailable" });
  }

  function startReconnecting() {
    if (!match.current) return;

    if (!reconnect.current) {
      const reconnectUntil = match.current.reconnectUntil ?? Date.now() + reconnectWindow;

      rememberMatch({ ...match.current, reconnectUntil });

      const remaining = Math.max(0, Math.min(reconnectWindow, reconnectUntil - Date.now()));

      reconnect.current = {
        deadlineTimer: window.setTimeout(resumeUnavailable, remaining),
      };
    }

    scheduleReconnect();
  }

  function scheduleReconnect() {
    const recovery = reconnect.current;
    const pausedMatch = match.current;

    if (!recovery || !pausedMatch) return;

    window.clearTimeout(recovery.attemptTimer);

    recovery.attemptTimer = window.setTimeout(() => {
      if (reconnect.current !== recovery) return;
      openSocket({ type: "resume", match_id: pausedMatch.id });
      // An unavailable network can leave the handshake or resume response pending.
      recovery.attemptTimer = window.setTimeout(() => {
        if (reconnect.current !== recovery) return;

        closeConnection();
        scheduleReconnect();
      }, reconnectAttemptTimeout);
    }, reconnectDelay);
  }

  function openSocket(request: SocketRequest) {
    const mode = request.type === "join" ? request.mode : "online";
    const url = new URL("/ws/game/", window.location.href);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";

    const socket = new WebSocket(url);
    connection.current = socket;

    let side = match.current?.side ?? null;

    socket.onopen = () => {
      if (connection.current !== socket) return;
      socket.send(JSON.stringify(request));
    };

    socket.onclose = () => {
      if (connection.current !== socket) return;

      connection.current = null;
      buffer.current = null;

      if (match.current) {
        if (!reconnect.current) {
          setStatus({ type: "reconnecting" });
        }

        startReconnecting();
        return;
      }

      setGameState(undefined);
      setStatus({ type: "disconnected" });
    };

    socket.onmessage = (event) => {
      if (connection.current !== socket) return;

      const message = parseMessage(event.data);

      switch (message?.type) {
        case "waiting":
          side = null;
          rememberMatch(null);
          buffer.current = null;
          setGameState(undefined);
          setStatus({ type: "waiting" });
          break;

        case "matched":
          side = message.side;

          if (Number.isSafeInteger(message.match_id) && message.match_id > 0) {
            rememberMatch({ id: message.match_id, side });
          }

          buffer.current = new GameStateBuffer();
          setStatus({ type: "playing", side });
          break;

        case "paused":
          stopReconnecting();

          if (match.current) {
            rememberMatch({
              id: match.current.id,
              side: match.current.side,
            });
          }

          buffer.current = null;
          setStatus({ type: "paused" });
          break;

        case "resumed":
          if (!match.current) break;

          stopReconnecting();
          side = message.side;
          rememberMatch({ id: match.current.id, side });

          if (message.input_ack !== null && Number.isSafeInteger(message.input_ack)) {
            inputSequence.current = Math.max(inputSequence.current, message.input_ack + 1);
          }

          buffer.current = new GameStateBuffer();
          setStatus({ type: "playing", side });
          break;

        case "state":
          if (mode !== "online") {
            if (!buffer.current) {
              buffer.current = new GameStateBuffer();
              setStatus({ type: "localPlaying", opponent: mode === "ai" ? "ai" : "human" });
            }

            const snapshot: GameSnapshot = {
              type: "state",
              state_seq: localStateSequence.current++,
              input_ack: { left: null, right: null },
              state: message.state,
            };

            buffer.current.push(snapshot, performance.now());
          } else if (
            Number.isSafeInteger(message.state_seq) &&
            message.state_seq !== undefined &&
            message.state_seq >= 0
          ) {
            buffer.current?.push(message as GameSnapshot, performance.now());
          }

          break;

        case "error":
          if (message.code === "resume_pending") {
            if (reconnect.current) {
              closeConnection();
              scheduleReconnect();
            }
            break;
          }

          if (message.code === "resume_unavailable") {
            resumeUnavailable();
            break;
          }

          stopReconnecting();
          rememberMatch(null);
          buffer.current = null;

          if (message.code === "match_save_failed") {
            setStatus({ type: "saveFailed" });
            break;
          }

          setGameState(undefined);
          closeConnection();
          setStatus({ type: "error", code: message.code });
          break;

        case "end":
          stopReconnecting();
          rememberMatch(null);
          buffer.current = null;
          closeConnection();

          if (mode === "local") {
            setStatus({ type: "localFinished", score: message.score });
          } else {
            setStatus({
              type: "finished",
              score: message.score,
              won: message.winner === (mode === "ai" ? "left" : side),
            });
          }

          break;
      }
    };
  }

  const restoreMatch = useEffectEvent(startReconnecting);

  useEffect(() => {
    restoreMatch();

    return () => {
      stopReconnecting();
      closeConnection();
    };
  }, [stopReconnecting, closeConnection]);

  const join = (mode: GameMode = "online", settings?: GameCustomization) => {
    if (connection.current || match.current) return;

    inputSequence.current = 0;
    localStateSequence.current = 0;

    setGameState(undefined);
    setStatus({ type: "connecting" });
    openSocket({ type: "join", mode, settings });
  };

  const leave = () => {
    if (reconnect.current || (match.current && connection.current?.readyState !== WebSocket.OPEN)) {
      return;
    }

    stopReconnecting();
    rememberMatch(null);
    buffer.current = null;
    closeConnection(true);
    setGameState(undefined);
    setStatus({ type: "idle" });
  };

  const retrySave = () => {
    const socket = connection.current;

    if (status.type !== "saveFailed" || socket?.readyState !== WebSocket.OPEN) {
      return;
    }

    socket.send(JSON.stringify({ type: "leave" }));
    setStatus({ type: "saving" });
  };

  return { status, gameState, join, leave, retrySave };
};
