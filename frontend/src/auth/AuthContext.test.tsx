import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getCurrentUser, logout } from "../api/auth";
import { startNotifications, stopNotifications } from "../api/notifications";
import { AuthProvider } from "./AuthContext";
import { useAuth } from "./useAuth";

vi.mock("../api/auth", () => ({
  getCurrentUser: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  signup: vi.fn(),
}));

vi.mock("../api/notifications", () => ({
  startNotifications: vi.fn(),
  stopNotifications: vi.fn(),
}));

const user = {
  id: 1,
  username: "ana",
  email: "ana@example.com",
  display_name: "Ana",
  avatar: "/default-avatar.png",
};

function LogoutButton() {
  const { user, logout } = useAuth();
  return user ? <button onClick={() => void logout()}>Log out</button> : <p>Logged out</p>;
}

describe("AuthProvider notifications", () => {
  afterEach(() => {
    vi.resetAllMocks();
  });

  it("opens the socket while logged in and closes it on logout", async () => {
    vi.mocked(getCurrentUser).mockResolvedValue(user);
    vi.mocked(logout).mockResolvedValue(undefined);
    render(
      <AuthProvider>
        <LogoutButton />
      </AuthProvider>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "Log out" }));
    expect(await screen.findByText("Logged out")).toBeInTheDocument();

    expect(startNotifications).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(stopNotifications).toHaveBeenCalledTimes(1));
  });

  it("does not open the socket for an anonymous visitor", async () => {
    vi.mocked(getCurrentUser).mockResolvedValue(null);
    render(
      <AuthProvider>
        <LogoutButton />
      </AuthProvider>,
    );

    expect(await screen.findByText("Logged out")).toBeInTheDocument();
    expect(startNotifications).not.toHaveBeenCalled();
  });
});
