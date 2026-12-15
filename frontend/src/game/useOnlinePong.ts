import { useCallback, useEffect, useRef, useState } from "react";
import { GameStateBuffer } from "./interpolation";
import type { GameSnapshot, GameState, PlayerSide } from "./interpolation";

type QueueError = "already_queued" | "already_in_match";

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
  | { type: "error"; code: QueueError }
  | { type: "finished"; score: GameState["score"]; won: boolean };

type ServerMessage =
  | { type: "waiting" }
  | { type: "matched"; side: PlayerSide; match_id: number }
  | { type: "paused" }
  | { type: "resumed"; side: PlayerSide; input_ack: number | null }
  | {
      type: "error";
      code: QueueError | "match_save_failed" | "resume_pending" | "resume_unavailable";
    }
  | { type: "end"; winner: PlayerSide; score: GameState["score"] }
  | GameSnapshot;

const upKeys = ["arrowup", "w"];
const downKeys = ["arrowdown", "s"];
const reconnectWindow = 15_000;
const reconnectDelay = 500;
const reconnectAttemptTimeout = 2_000;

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

    if (nextDirection === direction || socket.readyState !== WebSocket.OPEN) return;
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
  const [status, setStatus] = useState<MatchStatus>({ type: "idle" });
  const [gameState, setGameState] = useState<GameState>();
  const connection = useRef<WebSocket | null>(null);
  const buffer = useRef<GameStateBuffer | null>(null);
  const inputSequence = useRef(0);
  const match = useRef<{ id: number; side: PlayerSide } | null>(null);
  const reconnect = useRef<{ deadlineTimer: number; attemptTimer?: number } | null>(null);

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
    return () => {
      stopReconnecting();
      closeConnection();
    };
  }, [stopReconnecting, closeConnection]);

  useEffect(() => {
    const socket = connection.current;
    const matchBuffer = buffer.current;
    if (status.type !== "playing" || !socket || !matchBuffer) return;

    const stopInput = watchInput(socket, status.side, () => {
      if (connection.current !== socket || buffer.current !== matchBuffer) return;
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
    match.current = null;
    buffer.current = null;
    setGameState(undefined);
    setStatus({ type: "resumeUnavailable" });
  }

  function scheduleReconnect() {
    const recovery = reconnect.current;
    const pausedMatch = match.current;
    if (!recovery || !pausedMatch) return;

    window.clearTimeout(recovery.attemptTimer);
    recovery.attemptTimer = window.setTimeout(() => {
      if (reconnect.current !== recovery) return;
      openSocket(pausedMatch.id);
      // An unavailable network can leave the handshake or resume response pending.
      recovery.attemptTimer = window.setTimeout(() => {
        if (reconnect.current !== recovery) return;
        closeConnection();
        scheduleReconnect();
      }, reconnectAttemptTimeout);
    }, reconnectDelay);
  }

  function openSocket(resumeMatchId?: number) {
    const url = new URL("/ws/game/", window.location.href);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    const socket = new WebSocket(url);
    connection.current = socket;

    let side = match.current?.side ?? null;

    socket.onopen = () => {
      if (connection.current !== socket) return;
      const request =
        resumeMatchId === undefined
          ? { type: "join", mode: "online" }
          : { type: "resume", match_id: resumeMatchId };
      socket.send(JSON.stringify(request));
    };

    socket.onclose = () => {
      if (connection.current !== socket) return;
      connection.current = null;
      buffer.current = null;
      if (match.current) {
        if (!reconnect.current) {
          reconnect.current = {
            deadlineTimer: window.setTimeout(resumeUnavailable, reconnectWindow),
          };
          setStatus({ type: "reconnecting" });
        }
        scheduleReconnect();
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
          match.current = null;
          buffer.current = null;
          setGameState(undefined);
          setStatus({ type: "waiting" });
          break;
        case "matched":
          side = message.side;
          if (Number.isSafeInteger(message.match_id) && message.match_id > 0) {
            match.current = { id: message.match_id, side };
          }
          buffer.current = new GameStateBuffer();
          setStatus({ type: "playing", side });
          break;
        case "paused":
          stopReconnecting();
          buffer.current = null;
          setStatus({ type: "paused" });
          break;
        case "resumed":
          if (!match.current) break;
          stopReconnecting();
          side = message.side;
          match.current.side = side;
          if (message.input_ack !== null && Number.isSafeInteger(message.input_ack)) {
            inputSequence.current = Math.max(inputSequence.current, message.input_ack + 1);
          }
          buffer.current = new GameStateBuffer();
          setStatus({ type: "playing", side });
          break;
        case "state":
          if (Number.isSafeInteger(message.state_seq) && message.state_seq >= 0) {
            buffer.current?.push(message, performance.now());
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
          match.current = null;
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
          match.current = null;
          buffer.current = null;
          closeConnection();
          setStatus({ type: "finished", score: message.score, won: message.winner === side });
          break;
      }
    };
  }

  const join = () => {
    if (connection.current) return;
    inputSequence.current = 0;
    setGameState(undefined);
    setStatus({ type: "connecting" });
    openSocket();
  };

  const leave = () => {
    stopReconnecting();
    match.current = null;
    buffer.current = null;
    closeConnection(true);
    setGameState(undefined);
    setStatus({ type: "idle" });
  };

  const retrySave = () => {
    const socket = connection.current;
    if (status.type !== "saveFailed" || socket?.readyState !== WebSocket.OPEN) return;

    socket.send(JSON.stringify({ type: "leave" }));
    setStatus({ type: "saving" });
  };

  return { status, gameState, join, leave, retrySave };
};
