import type { PublicUser } from "./friends";

export type PresenceMessage = {
  type: "presence";
  data: { user_id: number; online: boolean };
};

export type FriendAddedMessage = {
  type: "friend_added";
  data: { from: PublicUser };
};

export type NotificationMessage = PresenceMessage | FriendAddedMessage;

export function subscribeToNotifications(
  onMessage: (message: NotificationMessage) => void,
): () => void {
  const url = new URL("/ws/notifications/", window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";

  const socket = new WebSocket(url);
  socket.onmessage = (event: MessageEvent<string>) => {
    onMessage(JSON.parse(event.data) as NotificationMessage);
  };

  return () => socket.close();
}
