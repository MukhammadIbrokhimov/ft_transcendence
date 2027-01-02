import { act, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, expect, it, vi } from "vitest";
import type { GameCustomization, GameSnapshot } from "../game/interpolation";
import { useOnlinePong } from "../game/useOnlinePong";
import "../i18n";
import GamePage from "./GamePage";

const matchStorageKey = "pong.activeMatch";

class TestSocket {
  static OPEN = 1;
  static last: TestSocket;

  readyState = TestSocket.OPEN;
  onopen?: () => void;
  onclose?: () => void;
  onmessage?: (event: MessageEvent) => void;
  send = vi.fn<(data: string) => void>();
  close = vi.fn();

  constructor(readonly url: URL) {
    TestSocket.last = this;
  }

  receive(message: object) {
    this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(message) }));
  }
}

const snapshot = (sequence: number, x: number): GameSnapshot => ({
  type: "state",
  state_seq: sequence,
  input_ack: { left: null, right: 2 },
  state: {
    ball: { x, y: 300 },
    left_paddle: { x: 10, y: 250 },
    right_paddle: { x: 775, y: 250 },
    score: { left: 0, right: 0 },
    winner: null,
    game_over: false,
  },
});

afterEach(() => {
  sessionStorage.removeItem(matchStorageKey);
  vi.useRealTimers();
  vi.restoreAllMocks();
});

it("renders local snapshots, handles completion, and cleans up before another match", () => {
  const requestFrame = vi.fn<(callback: FrameRequestCallback) => number>().mockReturnValue(1);
  const cancelFrame = vi.fn();

  vi.stubGlobal("WebSocket", TestSocket);
  vi.stubGlobal("requestAnimationFrame", requestFrame);
  vi.stubGlobal("cancelAnimationFrame", cancelFrame);

  render(<GamePage />);

  fireEvent.click(screen.getByRole("button", { name: "Local game" }));

  const socket = TestSocket.last;
  act(() => socket.onopen?.());

  expect(JSON.parse(socket.send.mock.calls[0][0])).toEqual({
    type: "join",
    mode: "local",
  });

  const state = {
    ...snapshot(0, 100).state,
    score: { left: 2, right: 1 },
  };

  act(() => socket.receive({ type: "state", state }));

  const renderFrame = requestFrame.mock.lastCall?.[0];
  expect(renderFrame).toBeDefined();

  act(() => renderFrame?.(performance.now()));

  expect(screen.getByTestId("pong-ball")).toHaveStyle({ left: "12.5%" });
  expect(screen.getByText("2 – 1")).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("Left: W/S — Right: ↑/↓");

  fireEvent.keyDown(window, { key: "w", code: "KeyW" });
  fireEvent.keyDown(window, { key: "ArrowDown", code: "ArrowDown" });

  expect(socket.send.mock.calls.slice(1).map(([data]) => JSON.parse(data))).toEqual([
    { type: "input", left: -1, right: 0 },
    { type: "input", left: -1, right: 1 },
  ]);

  socket.send.mockClear();

  act(() =>
    socket.receive({
      type: "end",
      winner: "left",
      score: { left: 5, right: 2 },
    }),
  );

  expect(screen.getByRole("status")).toHaveTextContent("Game over");
  expect(screen.getByText("5 – 2")).toBeInTheDocument();
  expect(socket.close).toHaveBeenCalledOnce();
  expect(cancelFrame).toHaveBeenCalledWith(1);

  fireEvent.keyDown(window, { key: "w", code: "KeyW" });
  expect(socket.send).not.toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Local game" }));

  const nextSocket = TestSocket.last;
  expect(nextSocket).not.toBe(socket);

  act(() => nextSocket.onopen?.());

  expect(JSON.parse(nextSocket.send.mock.calls[0][0])).toEqual({
    type: "join",
    mode: "local",
  });
});

it.each([
  { winner: "left", score: { left: 5, right: 3 }, result: "You won.", scoreText: "5 – 3" },
  { winner: "right", score: { left: 3, right: 5 }, result: "You lost.", scoreText: "3 – 5" },
])(
  "plays the left paddle against the AI and reports $result",
  ({ winner, score, result, scoreText }) => {
    const requestFrame = vi.fn<(callback: FrameRequestCallback) => number>().mockReturnValue(1);
    vi.stubGlobal("WebSocket", TestSocket);
    vi.stubGlobal("requestAnimationFrame", requestFrame);
    vi.stubGlobal("cancelAnimationFrame", vi.fn());

    render(<GamePage />);
    fireEvent.click(screen.getByRole("button", { name: "Play vs AI" }));

    const socket = TestSocket.last;
    act(() => socket.onopen?.());
    expect(socket.send).toHaveBeenCalledExactlyOnceWith(
      JSON.stringify({ type: "join", mode: "ai" }),
    );

    act(() => socket.receive({ type: "state", state: snapshot(0, 100).state }));
    act(() => requestFrame.mock.lastCall?.[0](performance.now()));
    expect(screen.getByTestId("pong-ball")).toHaveStyle({ left: "12.5%" });
    expect(screen.getByRole("status")).toHaveTextContent("You play on the left");
    expect(screen.getByRole("button", { name: "Leave" })).toBeEnabled();
    expect(sessionStorage.getItem(matchStorageKey)).toBeNull();

    fireEvent.keyDown(window, { key: "w", code: "KeyW" });
    fireEvent.keyUp(window, { key: "w", code: "KeyW" });
    fireEvent.keyDown(window, { key: "ArrowDown", code: "ArrowDown" });
    fireEvent.keyUp(window, { key: "ArrowDown", code: "ArrowDown" });
    expect(socket.send.mock.calls.slice(1).map(([data]) => JSON.parse(data))).toEqual([
      { type: "input", left: 0, right: 0, input_seq: 0 },
      { type: "input", left: -1, right: 0, input_seq: 1 },
      { type: "input", left: 0, right: 0, input_seq: 2 },
      { type: "input", left: 1, right: 0, input_seq: 3 },
      { type: "input", left: 0, right: 0, input_seq: 4 },
    ]);

    act(() => socket.receive({ type: "end", winner, score }));
    expect(screen.getByRole("status")).toHaveTextContent(result);
    expect(screen.getByText(scoreText)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Play vs AI" })).toBeEnabled();
    expect(socket.close).toHaveBeenCalledOnce();
  },
);

it("plays ordered snapshots and sends sequenced input on the assigned side", () => {
  const requestFrame = vi.fn<(callback: FrameRequestCallback) => number>().mockReturnValue(1);
  const cancelFrame = vi.fn();
  const now = vi.spyOn(performance, "now");
  vi.stubGlobal("WebSocket", TestSocket);
  vi.stubGlobal("requestAnimationFrame", requestFrame);
  vi.stubGlobal("cancelAnimationFrame", cancelFrame);

  render(<GamePage />);
  fireEvent.click(screen.getByRole("button", { name: "Find an opponent" }));
  const socket = TestSocket.last;
  expect(socket.url.pathname).toBe("/ws/game/");
  act(() => socket.onopen?.());
  expect(JSON.parse(socket.send.mock.calls[0][0])).toEqual({ type: "join", mode: "online" });

  act(() => socket.receive({ type: "matched", side: "right", match_id: 1 }));
  fireEvent.keyDown(window, { key: "ArrowDown" });
  fireEvent.keyDown(window, { key: "ArrowDown", repeat: true });
  fireEvent.keyUp(window, { key: "ArrowDown" });
  expect(socket.send.mock.calls.slice(1).map(([data]) => JSON.parse(data))).toEqual([
    { type: "input", left: 0, right: 0, input_seq: 0 },
    { type: "input", left: 0, right: 1, input_seq: 1 },
    { type: "input", left: 0, right: 0, input_seq: 2 },
  ]);

  now.mockReturnValue(100);
  act(() => socket.receive(snapshot(1, 100)));
  now.mockReturnValue(108);
  act(() => socket.receive(snapshot(1.5, 800)));
  now.mockReturnValue(117);
  act(() => socket.receive(snapshot(2, 200)));
  const renderFrame = requestFrame.mock.lastCall?.[0];
  expect(renderFrame).toBeDefined();
  act(() => renderFrame?.(100 + 50 + 0.5 * (1000 / 60)));
  const ball = screen.getByTestId("pong-ball");
  expect(Number.parseFloat(ball.style.left)).toBeCloseTo(18.75);

  act(() => {
    socket.receive({ type: "waiting" });
    fireEvent.keyDown(window, { key: "ArrowUp" });
  });
  expect(screen.getByRole("status")).toHaveTextContent("Waiting for an opponent");
  expect(sessionStorage.getItem(matchStorageKey)).toBeNull();
  expect(screen.queryByTestId("pong-ball")).not.toBeInTheDocument();
  expect(cancelFrame).toHaveBeenCalled();
  expect(socket.send).toHaveBeenCalledTimes(4);

  act(() => socket.receive({ type: "matched", side: "left", match_id: 2 }));
  fireEvent.keyDown(window, { key: "ArrowUp" });
  expect(socket.send.mock.calls.slice(4).map(([data]) => JSON.parse(data))).toEqual([
    { type: "input", left: 0, right: 0, input_seq: 3 },
    { type: "input", left: -1, right: 0, input_seq: 4 },
  ]);
});

it("renders the court and piece sizes from the server settings", () => {
  const requestFrame = vi.fn<(callback: FrameRequestCallback) => number>().mockReturnValue(1);
  vi.stubGlobal("WebSocket", TestSocket);
  vi.stubGlobal("requestAnimationFrame", requestFrame);
  vi.stubGlobal("cancelAnimationFrame", vi.fn());

  render(<GamePage />);
  fireEvent.click(screen.getByRole("button", { name: "Find an opponent" }));
  const socket = TestSocket.last;
  act(() => socket.onopen?.());
  act(() => socket.receive({ type: "matched", side: "left", match_id: 1 }));

  const customSnapshot = snapshot(0, 480);
  customSnapshot.state.ball.y = 240;
  customSnapshot.state.left_paddle = { x: 10, y: 120 };
  customSnapshot.state.right_paddle = { x: 935, y: 120 };
  customSnapshot.state.settings = {
    width: 960,
    height: 480,
    ball_speed: 8,
    ball_radius: 10,
    paddle_width: 15,
    paddle_height: 150,
    paddle_speed: 5,
    paddle_inset: 10,
    power_ups: true,
    map: "wide",
  };
  act(() => socket.receive(customSnapshot));
  act(() => requestFrame.mock.lastCall?.[0](performance.now()));

  expect(screen.getByRole("img", { name: "Pong" })).toHaveStyle({ aspectRatio: "960 / 480" });
  const leftPaddle = screen.getByTestId("pong-left-paddle");
  const rightPaddle = screen.getByTestId("pong-right-paddle");
  expect(leftPaddle).toHaveStyle({ top: "25%", height: "31.25%", width: "1.5625%" });
  expect(Number.parseFloat(leftPaddle.style.left)).toBeCloseTo((10 / 960) * 100);
  expect(rightPaddle).toHaveStyle({ top: "25%", height: "31.25%", width: "1.5625%" });
  expect(Number.parseFloat(rightPaddle.style.left)).toBeCloseTo((935 / 960) * 100);
  const ball = screen.getByTestId("pong-ball");
  expect(ball).toHaveStyle({ left: "50%", top: "50%" });
  expect(Number.parseFloat(ball.style.width)).toBeCloseTo((20 / 960) * 100);
  expect(Number.parseFloat(ball.style.height)).toBeCloseTo((20 / 480) * 100);
});

it("sends custom settings on join and resumes using only the match ID", () => {
  vi.useFakeTimers();
  vi.stubGlobal("WebSocket", TestSocket);
  vi.stubGlobal("requestAnimationFrame", vi.fn().mockReturnValue(1));
  vi.stubGlobal("cancelAnimationFrame", vi.fn());

  const { result } = renderHook(() => useOnlinePong());
  const settings: GameCustomization = { ball_speed: 8, paddle_height: 150, map: "wide" };
  act(() => result.current.join("online", settings));
  const socket = TestSocket.last;
  act(() => socket.onopen?.());
  expect(socket.send).toHaveBeenCalledExactlyOnceWith(
    JSON.stringify({ type: "join", mode: "online", settings }),
  );

  act(() => socket.receive({ type: "matched", side: "left", match_id: 15 }));
  act(() => socket.onclose?.());
  advanceTime(500);
  const resumedSocket = TestSocket.last;
  expect(resumedSocket).not.toBe(socket);
  act(() => resumedSocket.onopen?.());
  expect(resumedSocket.send).toHaveBeenCalledExactlyOnceWith(
    JSON.stringify({ type: "resume", match_id: 15 }),
  );
});

it("shows the invalid settings error and allows a new join", () => {
  vi.stubGlobal("WebSocket", TestSocket);
  render(<GamePage />);
  fireEvent.click(screen.getByRole("button", { name: "Find an opponent" }));
  const socket = TestSocket.last;
  act(() => socket.onopen?.());
  act(() => socket.receive({ type: "error", code: "invalid_settings" }));
  expect(screen.getByRole("status")).toHaveTextContent("The game settings are invalid.");
  expect(socket.close).toHaveBeenCalledOnce();
  expect(screen.getByRole("button", { name: "Find an opponent" })).toBeEnabled();
});

it("clears the board and score after a queue error during a match", () => {
  const requestFrame = vi.fn<(callback: FrameRequestCallback) => number>().mockReturnValue(1);
  vi.stubGlobal("WebSocket", TestSocket);
  vi.stubGlobal("requestAnimationFrame", requestFrame);
  vi.stubGlobal("cancelAnimationFrame", vi.fn());

  render(<GamePage />);
  fireEvent.click(screen.getByRole("button", { name: "Find an opponent" }));
  const socket = TestSocket.last;
  act(() => socket.onopen?.());
  act(() => {
    socket.receive({ type: "matched", side: "left", match_id: 1 });
    socket.receive(snapshot(0, 100));
  });
  const renderFrame = requestFrame.mock.lastCall?.[0];
  act(() => renderFrame?.(performance.now()));
  expect(screen.getByTestId("pong-ball")).toBeInTheDocument();
  expect(screen.getByText("0 – 0")).toBeInTheDocument();

  act(() => {
    socket.receive({ type: "error", code: "already_in_match" });
    renderFrame?.(performance.now());
  });

  expect(screen.getByRole("status")).toHaveTextContent("Your account is already playing a match.");
  expect(sessionStorage.getItem(matchStorageKey)).toBeNull();
  expect(screen.queryByTestId("pong-ball")).not.toBeInTheDocument();
  expect(screen.queryByText("0 – 0")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Find an opponent" })).toBeEnabled();
});

const startReconnectableMatch = () => {
  vi.useFakeTimers();
  const requestFrame = vi.fn<(callback: FrameRequestCallback) => number>().mockReturnValue(1);
  const cancelFrame = vi.fn();
  vi.stubGlobal("WebSocket", TestSocket);
  vi.stubGlobal("requestAnimationFrame", requestFrame);
  vi.stubGlobal("cancelAnimationFrame", cancelFrame);

  const { unmount } = render(<GamePage />);
  fireEvent.click(screen.getByRole("button", { name: "Find an opponent" }));
  const socket = TestSocket.last;
  act(() => socket.onopen?.());
  act(() => {
    socket.receive({ type: "matched", side: "left", match_id: 17 });
    socket.receive(snapshot(0, 100));
  });
  act(() => requestFrame.mock.lastCall?.[0](performance.now()));
  return { socket, requestFrame, cancelFrame, unmount };
};

const advanceTime = (milliseconds: number) => {
  act(() => {
    vi.advanceTimersByTime(milliseconds);
  });
};

it("reconnects to the same match and waits for both players before restoring input", () => {
  const { socket, requestFrame, cancelFrame } = startReconnectableMatch();
  const renderFrame = requestFrame.mock.lastCall?.[0];
  socket.send.mockClear();

  act(() => {
    socket.onclose?.();
    fireEvent.keyDown(window, { key: "ArrowUp" });
    renderFrame?.(performance.now() + 100);
  });
  expect(screen.getByRole("status")).toHaveTextContent("Reconnecting");
  expect(screen.queryByRole("button", { name: "Leave" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Find an opponent" })).not.toBeInTheDocument();
  expect(screen.getByTestId("pong-ball")).toHaveStyle({ left: "12.5%" });
  expect(cancelFrame).toHaveBeenCalled();
  expect(socket.send).not.toHaveBeenCalled();

  advanceTime(500);
  const pendingSocket = TestSocket.last;
  act(() => pendingSocket.onopen?.());
  expect(pendingSocket.send).toHaveBeenCalledExactlyOnceWith(
    JSON.stringify({ type: "resume", match_id: 17 }),
  );
  act(() => pendingSocket.receive({ type: "error", code: "resume_pending" }));
  expect(pendingSocket.close).toHaveBeenCalledOnce();
  expect(screen.getByRole("status")).toHaveTextContent("Reconnecting");
  expect(screen.queryByRole("button", { name: "Leave" })).not.toBeInTheDocument();

  advanceTime(500);
  const resumedSocket = TestSocket.last;
  expect(resumedSocket).not.toBe(pendingSocket);
  act(() => resumedSocket.onopen?.());
  expect(resumedSocket.send).toHaveBeenCalledExactlyOnceWith(
    JSON.stringify({ type: "resume", match_id: 17 }),
  );

  act(() => resumedSocket.receive({ type: "paused" }));
  advanceTime(15_000);
  expect(TestSocket.last).toBe(resumedSocket);
  expect(resumedSocket.close).not.toHaveBeenCalled();
  expect(screen.getByRole("status")).toHaveTextContent("Match paused.");
  expect(screen.getByTestId("pong-ball")).toHaveStyle({ left: "12.5%" });

  act(() => {
    resumedSocket.receive({ type: "resumed", side: "left", input_ack: 9 });
    resumedSocket.receive(snapshot(1, 200));
  });
  act(() => requestFrame.mock.lastCall?.[0](performance.now()));
  expect(screen.getByRole("status")).toHaveTextContent("You play on the left.");
  expect(screen.getByTestId("pong-ball")).toHaveStyle({ left: "25%" });
  fireEvent.keyDown(window, { key: "ArrowUp" });
  expect(resumedSocket.send.mock.calls.slice(1).map(([data]) => JSON.parse(data))).toEqual([
    { type: "input", left: 0, right: 0, input_seq: 10 },
    { type: "input", left: -1, right: 0, input_seq: 11 },
  ]);
});

it.each(["deadline", "server rejection"])("stops trying to resume after %s", (termination) => {
  const { socket } = startReconnectableMatch();
  act(() => socket.onclose?.());

  if (termination === "server rejection") {
    advanceTime(500);
    const resumedSocket = TestSocket.last;
    act(() => resumedSocket.onopen?.());
    act(() => resumedSocket.receive({ type: "error", code: "resume_unavailable" }));
  } else {
    advanceTime(14_999);
    expect(screen.getByRole("status")).toHaveTextContent("Reconnecting");
    advanceTime(1);
  }

  const lastSocket = TestSocket.last;
  expect(lastSocket.close).toHaveBeenCalledOnce();
  expect(screen.getByRole("status")).toHaveTextContent(
    "The match is no longer available to rejoin.",
  );
  expect(sessionStorage.getItem(matchStorageKey)).toBeNull();
  expect(screen.getByRole("button", { name: "Find an opponent" })).toBeEnabled();
  advanceTime(15_000);
  expect(TestSocket.last).toBe(lastSocket);
});

it("resumes the stored match automatically after the game page reloads", () => {
  const { socket, unmount } = startReconnectableMatch();
  expect(JSON.parse(sessionStorage.getItem(matchStorageKey) ?? "null")).toEqual({
    id: 17,
    side: "left",
  });
  socket.send.mockClear();
  unmount();
  expect(socket.close).toHaveBeenCalledOnce();
  expect(socket.send).not.toHaveBeenCalled();

  render(
    <StrictMode>
      <GamePage />
    </StrictMode>,
  );
  expect(screen.getByRole("status")).toHaveTextContent("Reconnecting");
  expect(screen.queryByRole("button", { name: "Leave" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Find an opponent" })).not.toBeInTheDocument();

  advanceTime(500);
  const resumedSocket = TestSocket.last;
  expect(resumedSocket).not.toBe(socket);
  act(() => resumedSocket.onopen?.());
  expect(resumedSocket.send).toHaveBeenCalledExactlyOnceWith(
    JSON.stringify({ type: "resume", match_id: 17 }),
  );
  act(() => resumedSocket.receive({ type: "resumed", side: "left", input_ack: 9 }));
  expect(screen.getByRole("status")).toHaveTextContent("You play on the left.");
  expect(screen.getByRole("button", { name: "Leave" })).toBeEnabled();
  expect(JSON.parse(sessionStorage.getItem(matchStorageKey) ?? "null")).toEqual({
    id: 17,
    side: "left",
  });
  fireEvent.keyDown(window, { key: "ArrowUp" });
  expect(resumedSocket.send.mock.calls.slice(1).map(([data]) => JSON.parse(data))).toEqual([
    { type: "input", left: 0, right: 0, input_seq: 10 },
    { type: "input", left: -1, right: 0, input_seq: 11 },
  ]);

  act(() => resumedSocket.receive({ type: "end", winner: "left", score: { left: 5, right: 2 } }));
  expect(screen.getByRole("status")).toHaveTextContent("You won.");
  expect(sessionStorage.getItem(matchStorageKey)).toBeNull();
});

it("preserves the original reconnect deadline across a page reload", () => {
  const { socket, unmount } = startReconnectableMatch();
  const reconnectUntil = Date.now() + 15_000;
  act(() => socket.onclose?.());
  expect(JSON.parse(sessionStorage.getItem(matchStorageKey) ?? "null")).toEqual({
    id: 17,
    side: "left",
    reconnectUntil,
  });

  advanceTime(10_000);
  unmount();
  render(<GamePage />);
  expect(screen.getByRole("status")).toHaveTextContent("Reconnecting");
  advanceTime(4_999);
  expect(screen.getByRole("status")).toHaveTextContent("Reconnecting");
  advanceTime(1);
  expect(screen.getByRole("status")).toHaveTextContent(
    "The match is no longer available to rejoin.",
  );
  expect(sessionStorage.getItem(matchStorageKey)).toBeNull();
  expect(screen.getByRole("button", { name: "Find an opponent" })).toBeEnabled();
  const lastSocket = TestSocket.last;
  advanceTime(15_000);
  expect(TestSocket.last).toBe(lastSocket);
});

it("pauses for a disconnected opponent and still allows an immediate leave", () => {
  const { socket } = startReconnectableMatch();
  socket.send.mockClear();
  act(() => socket.receive({ type: "paused" }));
  advanceTime(1_000);
  expect(TestSocket.last).toBe(socket);
  expect(screen.getByRole("status")).toHaveTextContent("Match paused.");
  expect(screen.getByTestId("pong-ball")).toHaveStyle({ left: "12.5%" });

  fireEvent.click(screen.getByRole("button", { name: "Leave" }));
  expect(socket.send).toHaveBeenCalledExactlyOnceWith(JSON.stringify({ type: "leave" }));
  expect(sessionStorage.getItem(matchStorageKey)).toBeNull();
  expect(socket.close).toHaveBeenCalledOnce();
  act(() => socket.onclose?.());
  advanceTime(15_000);
  expect(TestSocket.last).toBe(socket);
});

it("cancels a scheduled reconnect when the game page unmounts", () => {
  const { socket, unmount } = startReconnectableMatch();
  act(() => socket.onclose?.());
  unmount();
  advanceTime(15_000);
  expect(TestSocket.last).toBe(socket);
});

it("keeps the match connection open to retry saving the result", () => {
  const requestFrame = vi.fn<(callback: FrameRequestCallback) => number>().mockReturnValue(1);
  const cancelFrame = vi.fn();
  vi.stubGlobal("WebSocket", TestSocket);
  vi.stubGlobal("requestAnimationFrame", requestFrame);
  vi.stubGlobal("cancelAnimationFrame", cancelFrame);

  render(<GamePage />);
  fireEvent.click(screen.getByRole("button", { name: "Find an opponent" }));
  const socket = TestSocket.last;
  act(() => socket.onopen?.());
  act(() => {
    socket.receive({ type: "matched", side: "left", match_id: 1 });
    socket.receive(snapshot(0, 100));
  });
  const renderFrame = requestFrame.mock.lastCall?.[0];
  act(() => renderFrame?.(performance.now()));
  expect(screen.getByTestId("pong-ball")).toHaveStyle({ left: "12.5%" });
  socket.send.mockClear();

  const saveFailed = { type: "error", code: "match_save_failed" };
  act(() => {
    socket.receive(saveFailed);
    fireEvent.keyDown(window, { key: "ArrowDown" });
    socket.receive(snapshot(1, 200));
    renderFrame?.(performance.now() + 100);
  });

  expect(screen.getByRole("status")).toHaveTextContent("The match result could not be saved.");
  expect(screen.getByTestId("pong-ball")).toHaveStyle({ left: "12.5%" });
  expect(cancelFrame).toHaveBeenCalled();
  expect(socket.close).not.toHaveBeenCalled();
  expect(socket.send).not.toHaveBeenCalled();

  fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
  expect(screen.getByRole("button", { name: "Saving result…" })).toBeDisabled();
  expect(socket.send).toHaveBeenLastCalledWith(JSON.stringify({ type: "leave" }));
  expect(socket.close).not.toHaveBeenCalled();

  act(() => socket.receive(saveFailed));
  fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
  expect(socket.send).toHaveBeenCalledTimes(2);
  expect(socket.send).toHaveBeenLastCalledWith(JSON.stringify({ type: "leave" }));
  expect(socket.close).not.toHaveBeenCalled();

  act(() => socket.receive({ type: "end", winner: "left", score: { left: 5, right: 2 } }));
  expect(screen.getByRole("status")).toHaveTextContent("You won.");
  expect(screen.getByText("5 – 2")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Find an opponent" })).toBeEnabled();
  expect(socket.close).toHaveBeenCalledOnce();
});

it("preserves typing and shortcuts while releasing held Pong keys", () => {
  vi.stubGlobal("WebSocket", TestSocket);
  vi.stubGlobal("requestAnimationFrame", vi.fn().mockReturnValue(1));
  vi.stubGlobal("cancelAnimationFrame", vi.fn());

  render(
    <>
      <input aria-label="Player name" />
      <textarea aria-label="Notes" />
      <GamePage />
    </>,
  );
  fireEvent.click(screen.getByRole("button", { name: "Find an opponent" }));
  const socket = TestSocket.last;
  act(() => socket.onopen?.());
  act(() => socket.receive({ type: "matched", side: "right", match_id: 1 }));
  socket.send.mockClear();

  const dispatchKey = (
    target: HTMLElement | Window,
    type: "keydown" | "keyup",
    init: KeyboardEventInit,
  ) => {
    const event = new KeyboardEvent(type, { ...init, bubbles: true, cancelable: true });
    fireEvent(target, event);
    return event.defaultPrevented;
  };
  const name = screen.getByRole("textbox", { name: "Player name" });
  const notes = screen.getByRole("textbox", { name: "Notes" });
  const up = { key: "w", code: "KeyW" };
  const down = { key: "s", code: "KeyS" };

  name.focus();
  expect(dispatchKey(name, "keydown", up)).toBe(false);
  expect(dispatchKey(name, "keyup", up)).toBe(false);
  notes.focus();
  expect(dispatchKey(notes, "keydown", { key: "ArrowDown", code: "ArrowDown" })).toBe(false);
  expect(dispatchKey(notes, "keyup", { key: "ArrowDown", code: "ArrowDown" })).toBe(false);
  notes.blur();

  for (const modifier of ["ctrlKey", "metaKey", "altKey", "shiftKey"] as const) {
    const shortcut = { ...down, [modifier]: true };
    expect(dispatchKey(window, "keydown", shortcut)).toBe(false);
    expect(dispatchKey(window, "keyup", shortcut)).toBe(false);
  }
  expect(socket.send).not.toHaveBeenCalled();

  expect(dispatchKey(window, "keydown", up)).toBe(true);
  notes.focus();
  expect(dispatchKey(notes, "keyup", up)).toBe(false);
  notes.blur();

  expect(dispatchKey(window, "keydown", down)).toBe(true);
  expect(dispatchKey(window, "keyup", { key: "ß", code: down.code, altKey: true })).toBe(false);

  expect(socket.send.mock.calls.map(([data]) => JSON.parse(data))).toEqual([
    { type: "input", left: 0, right: -1, input_seq: 1 },
    { type: "input", left: 0, right: 0, input_seq: 2 },
    { type: "input", left: 0, right: 1, input_seq: 3 },
    { type: "input", left: 0, right: 0, input_seq: 4 },
  ]);
});
