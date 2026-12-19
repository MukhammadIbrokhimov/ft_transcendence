import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { GameSnapshot } from "../game/interpolation";
import "../i18n";
import GamePage from "./GamePage";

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

afterEach(() => vi.restoreAllMocks());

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

  act(() => socket.receive({ type: "matched", side: "right" }));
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
  expect(screen.queryByTestId("pong-ball")).not.toBeInTheDocument();
  expect(cancelFrame).toHaveBeenCalled();
  expect(socket.send).toHaveBeenCalledTimes(4);

  act(() => socket.receive({ type: "matched", side: "left" }));
  fireEvent.keyDown(window, { key: "ArrowUp" });
  expect(socket.send.mock.calls.slice(4).map(([data]) => JSON.parse(data))).toEqual([
    { type: "input", left: 0, right: 0, input_seq: 3 },
    { type: "input", left: -1, right: 0, input_seq: 4 },
  ]);
});

it.each([
  {
    event: "a socket close",
    disconnect: (socket: TestSocket) => socket.onclose?.(),
    status: "The connection closed.",
  },
  {
    event: "a server error",
    disconnect: (socket: TestSocket) => socket.receive({ type: "error", code: "already_in_match" }),
    status: "Your account is already playing a match.",
  },
])("clears the board and score after $event during a match", ({ disconnect, status }) => {
  const requestFrame = vi.fn<(callback: FrameRequestCallback) => number>().mockReturnValue(1);
  vi.stubGlobal("WebSocket", TestSocket);
  vi.stubGlobal("requestAnimationFrame", requestFrame);
  vi.stubGlobal("cancelAnimationFrame", vi.fn());

  render(<GamePage />);
  fireEvent.click(screen.getByRole("button", { name: "Find an opponent" }));
  const socket = TestSocket.last;
  act(() => socket.onopen?.());
  act(() => {
    socket.receive({ type: "matched", side: "left" });
    socket.receive(snapshot(0, 100));
  });
  const renderFrame = requestFrame.mock.lastCall?.[0];
  act(() => renderFrame?.(performance.now()));
  expect(screen.getByTestId("pong-ball")).toBeInTheDocument();
  expect(screen.getByText("0 – 0")).toBeInTheDocument();

  act(() => {
    disconnect(socket);
    renderFrame?.(performance.now());
  });

  expect(screen.getByRole("status")).toHaveTextContent(status);
  expect(screen.queryByTestId("pong-ball")).not.toBeInTheDocument();
  expect(screen.queryByText("0 – 0")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Find an opponent" })).toBeEnabled();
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
    socket.receive({ type: "matched", side: "left" });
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
  act(() => socket.receive({ type: "matched", side: "right" }));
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
