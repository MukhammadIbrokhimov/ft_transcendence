import { fireEvent, render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getCurrentUser } from "../api/auth";
import "../i18n";
import { AuthProvider } from "./AuthContext";
import ProtectedRoute from "./ProtectedRoute";

vi.mock("../api/auth", () => ({
  getCurrentUser: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  signup: vi.fn(),
}));

const authenticatedUser = {
  id: 1,
  username: "test",
  email: "test@example.com",
  display_name: "Test User",
  avatar: "/default-avatar.png",
};

function renderProtectedRoute() {
  const router = createMemoryRouter(
    [
      { path: "/login", element: <p>Login page</p> },
      {
        element: <ProtectedRoute />,
        children: [{ path: "/profile", element: <p>Profile page</p> }],
      },
    ],
    { initialEntries: ["/profile"] },
  );

  return render(
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>,
  );
}

describe("ProtectedRoute", () => {
  afterEach(() => {
    vi.resetAllMocks();
  });

  it("shows a retry after a session-check error and keeps the route protected", async () => {
    vi.mocked(getCurrentUser)
      .mockRejectedValueOnce(new Error("Backend unavailable"))
      .mockResolvedValueOnce(authenticatedUser);

    renderProtectedRoute();

    expect(await screen.findByRole("button", { name: "Retry" })).toBeInTheDocument();
    expect(screen.queryByText("Login page")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByText("Profile page")).toBeInTheDocument();
    expect(getCurrentUser).toHaveBeenCalledTimes(2);
  });

  it("redirects to login when the session check returns no user", async () => {
    vi.mocked(getCurrentUser).mockResolvedValueOnce(null);

    renderProtectedRoute();

    expect(await screen.findByText("Login page")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
  });
});
