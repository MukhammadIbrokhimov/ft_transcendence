import type { PublicUser } from "./friends";

export type PresenceMessage = {
  type: "presence";
  data: { user_id: number; online: boolean };
};

export type FriendAddedMessage = {
  type: "friend_added";
  data: { from: PublicUser };
};

// Not sent by the server: we send it to the listeners when the socket comes back after a drop.
export type ReconnectedMessage = {
  type: "reconnected";
};

export type NotificationMessage = PresenceMessage | FriendAddedMessage | ReconnectedMessage;

type Listener = (message: NotificationMessage) => void;

export const RECONNECT_DELAY_MS = 2000;

const listeners = new Set<Listener>();
let socket: WebSocket | null = null;
let running = false;
let retryTimer: ReturnType<typeof setTimeout> | undefined;

function tellListeners(message: NotificationMessage) {
  listeners.forEach((listener) => listener(message));
}

function open(isRetry: boolean) {
  const url = new URL("/ws/notifications/", window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";

  const current = new WebSocket(url);
  socket = current;

  current.onopen = () => {
    if (isRetry) {
      tellListeners({ type: "reconnected" });
    }
  };
  current.onmessage = (event: MessageEvent<string>) => {
    tellListeners(JSON.parse(event.data) as NotificationMessage);
  };
  current.onclose = () => {
    if (socket !== current) {
      return;
    }
    socket = null;
    if (running) {
      retryTimer = setTimeout(() => open(true), RECONNECT_DELAY_MS);
    }
  };
}

export function startNotifications(): void {
  if (running) {
    return;
  }
  running = true;
  open(false);
}

export function stopNotifications(): void {
  running = false;
  clearTimeout(retryTimer);
  socket?.close();
  socket = null;
}

// Pages only listen. Returns the function that stops listening.
export function subscribeToNotifications(onMessage: Listener): () => void {
  listeners.add(onMessage);
  return () => {
    listeners.delete(onMessage);
  };
}
