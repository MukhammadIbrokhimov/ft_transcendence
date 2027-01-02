import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { addFriend, getFriends, removeFriend, searchUsers, type Friend } from "../api/friends";
import { subscribeToNotifications, type NotificationMessage } from "../api/notifications";
import "../i18n";
import FriendsPage from "./FriendsPage";

vi.mock("../api/friends", () => ({
  getFriends: vi.fn(),
  addFriend: vi.fn(),
  removeFriend: vi.fn(),
  searchUsers: vi.fn(),
}));

vi.mock("../api/notifications", () => ({
  subscribeToNotifications: vi.fn(),
}));

const bob: Friend = {
  id: 2,
  username: "bob",
  display_name: "Bob",
  avatar: "/default-avatar.png",
  online: false,
};

const cleo = {
  id: 3,
  username: "cleo",
  display_name: "Cleo",
  avatar: "/default-avatar.png",
};

// The function the page gave to subscribeToNotifications: call it to "send" a message.
let sendMessage: (message: NotificationMessage) => void;
const closeSocket = vi.fn();

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getFriends).mockResolvedValue([bob]);
  vi.mocked(subscribeToNotifications).mockImplementation((onMessage) => {
    sendMessage = onMessage;
    return closeSocket;
  });
});

describe("FriendsPage", () => {
  it("shows the friends with their status", async () => {
    render(<FriendsPage />);

    expect(screen.getByText("Loading...")).toBeInTheDocument();
    expect(await screen.findByText("Bob")).toBeInTheDocument();
    expect(screen.getByText("Offline")).toBeInTheDocument();
  });

  it("says so when there are no friends", async () => {
    vi.mocked(getFriends).mockResolvedValue([]);
    render(<FriendsPage />);

    expect(await screen.findByText("No friends yet.")).toBeInTheDocument();
  });

  it("shows an error when the list cannot be loaded", async () => {
    vi.mocked(getFriends).mockRejectedValue(new Error("500"));
    render(<FriendsPage />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load your friends.");
  });

  it("moves the dot when a presence message arrives", async () => {
    render(<FriendsPage />);
    await screen.findByText("Bob");

    act(() => sendMessage({ type: "presence", data: { user_id: 2, online: true } }));

    expect(screen.getByText("Online")).toBeInTheDocument();
  });

  it("removes a friend", async () => {
    vi.mocked(removeFriend).mockResolvedValue(undefined);
    render(<FriendsPage />);

    fireEvent.click(await screen.findByRole("button", { name: "Remove Bob" }));

    expect(await screen.findByText("No friends yet.")).toBeInTheDocument();
    expect(removeFriend).toHaveBeenCalledWith(2);
  });

  it("searches users and adds one", async () => {
    vi.mocked(searchUsers).mockResolvedValue([cleo]);
    vi.mocked(addFriend).mockResolvedValue(cleo);
    render(<FriendsPage />);
    await screen.findByText("Bob");

    fireEvent.change(screen.getByRole("searchbox", { name: "Search users by name" }), {
      target: { value: "cle" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    vi.mocked(getFriends).mockResolvedValue([bob, { ...cleo, online: true }]);
    fireEvent.click(await screen.findByRole("button", { name: "Add Cleo" }));

    expect(await screen.findByText("Friend")).toBeInTheDocument();
    expect(searchUsers).toHaveBeenCalledWith("cle");
    expect(addFriend).toHaveBeenCalledWith(3);
  });

  it("closes the socket when the page goes away", async () => {
    const { unmount } = render(<FriendsPage />);
    await screen.findByText("Bob");

    unmount();

    expect(closeSocket).toHaveBeenCalledTimes(1);
  });

  it("reloads the list when the socket comes back", async () => {
    render(<FriendsPage />);
    await screen.findByText("Bob");

    vi.mocked(getFriends).mockResolvedValue([{ ...bob, online: true }]);
    act(() => sendMessage({ type: "reconnected" }));

    expect(await screen.findByText("Online")).toBeInTheDocument();
    expect(getFriends).toHaveBeenCalledTimes(2);
  });

  it("hides the load error once a later load works", async () => {
    vi.mocked(getFriends).mockRejectedValueOnce(new Error("500"));
    render(<FriendsPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load your friends.");

    act(() => sendMessage({ type: "reconnected" }));

    expect(await screen.findByText("Bob")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
