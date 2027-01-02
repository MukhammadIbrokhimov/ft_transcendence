import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  RECONNECT_DELAY_MS,
  startNotifications,
  stopNotifications,
  subscribeToNotifications,
  type NotificationMessage,
} from "./notifications";

// A pretend WebSocket: the test calls onopen / onmessage / onclose by hand.
class FakeSocket {
  static created: FakeSocket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  close = vi.fn();

  constructor() {
    FakeSocket.created.push(this);
  }
}

beforeEach(() => {
  FakeSocket.created = [];
  vi.useFakeTimers();
  vi.stubGlobal("WebSocket", FakeSocket);
});

afterEach(() => {
  stopNotifications();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("notifications socket", () => {
  it("opens one socket and passes its messages to every listener", () => {
    const first = vi.fn();
    const second = vi.fn();
    subscribeToNotifications(first);
    const stopSecond = subscribeToNotifications(second);

    startNotifications();
    startNotifications();
    expect(FakeSocket.created).toHaveLength(1);

    const message: NotificationMessage = { type: "presence", data: { user_id: 2, online: true } };
    FakeSocket.created[0].onmessage?.({ data: JSON.stringify(message) });
    expect(first).toHaveBeenCalledWith(message);
    expect(second).toHaveBeenCalledWith(message);

    stopSecond();
    FakeSocket.created[0].onmessage?.({ data: JSON.stringify(message) });
    expect(first).toHaveBeenCalledTimes(2);
    expect(second).toHaveBeenCalledTimes(1);
  });

  it("reconnects after a drop and tells the listeners", () => {
    const listener = vi.fn();
    subscribeToNotifications(listener);
    startNotifications();

    FakeSocket.created[0].onclose?.();
    expect(FakeSocket.created).toHaveLength(1);

    vi.advanceTimersByTime(RECONNECT_DELAY_MS);
    expect(FakeSocket.created).toHaveLength(2);

    FakeSocket.created[1].onopen?.();
    expect(listener).toHaveBeenCalledWith({ type: "reconnected" });
  });

  it("does not reconnect after stop", () => {
    startNotifications();
    const socket = FakeSocket.created[0];

    stopNotifications();
    expect(socket.close).toHaveBeenCalled();
    socket.onclose?.();
    vi.advanceTimersByTime(RECONNECT_DELAY_MS * 5);

    expect(FakeSocket.created).toHaveLength(1);
  });
});
