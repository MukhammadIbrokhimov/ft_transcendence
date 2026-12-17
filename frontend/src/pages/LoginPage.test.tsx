import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../auth/AuthContext";
import "../i18n";
import LoginPage from "./LoginPage";

vi.mock("../api/auth", () => ({
  getCurrentUser: vi.fn().mockResolvedValue(null),
  login: vi.fn(),
  logout: vi.fn(),
  signup: vi.fn(),
}));

function renderLoginPage(url: string) {
  const router = createMemoryRouter([{ path: "/login", element: <LoginPage /> }], {
    initialEntries: [url],
  });

  render(
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>,
  );
}

describe("LoginPage GitHub login", () => {
  it("links the GitHub button to the backend", async () => {
    renderLoginPage("/login");

    const link = await screen.findByRole("link", { name: "Login with GitHub" });
    expect(link).toHaveAttribute("href", "/api/auth/github/login");
  });

  it("shows the message for a known error code", async () => {
    renderLoginPage("/login?github_error=access_denied");

    expect(await screen.findByRole("alert")).toHaveTextContent("GitHub login was cancelled.");
  });

  it("shows the generic message for an unknown error code", async () => {
    renderLoginPage("/login?github_error=hola");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "We could not reach GitHub. Please try again later.",
    );
  });

  it("shows no error without github_error", async () => {
    renderLoginPage("/login");

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
