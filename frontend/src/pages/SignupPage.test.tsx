import { act, fireEvent, render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { signup } from "../api/auth";
import { AuthProvider } from "../auth/AuthContext";
import i18n from "../i18n";
import SignupPage from "./SignupPage";

vi.mock("../api/auth", () => ({
  getCurrentUser: vi.fn().mockResolvedValue(null),
  login: vi.fn(),
  logout: vi.fn(),
  signup: vi.fn(),
}));

function renderSignupPage() {
  const router = createMemoryRouter([{ path: "/signup", element: <SignupPage /> }], {
    initialEntries: ["/signup"],
  });

  render(
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>,
  );
}

function fillSignupForm() {
  fireEvent.change(screen.getByLabelText("Display Name"), {
    target: { value: "Test User" },
  });
  fireEvent.change(screen.getByLabelText("Username"), {
    target: { value: "testuser" },
  });
  fireEvent.change(screen.getByLabelText("Email"), {
    target: { value: "test@example.com" },
  });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: "strong-password-123" },
  });
  fireEvent.change(screen.getByLabelText("Confirm Password"), {
    target: { value: "strong-password-123" },
  });
}

describe("SignupPage", () => {
  afterEach(async () => {
    vi.clearAllMocks();
    await act(async () => i18n.changeLanguage("en"));
  });

  it("shows an unmapped backend message instead of a generic error", async () => {
    vi.mocked(signup).mockRejectedValueOnce(
      new ApiError(400, {
        password: ["The password is too similar to the username."],
      }),
    );
    renderSignupPage();

    fillSignupForm();
    fireEvent.click(screen.getByRole("button", { name: "Signup" }));

    expect(
      await screen.findByText("The password is too similar to the username."),
    ).toBeInTheDocument();
  });

  it("stores mapped translation keys so errors update with the selected language", async () => {
    vi.mocked(signup).mockRejectedValueOnce(
      new ApiError(400, { password: ["This password is too common."] }),
    );
    renderSignupPage();

    fillSignupForm();
    fireEvent.click(screen.getByRole("button", { name: "Signup" }));

    expect(await screen.findByText("Password is too common")).toBeInTheDocument();

    await act(async () => i18n.changeLanguage("de"));

    expect(await screen.findByText("Passwort ist zu häufig")).toBeInTheDocument();
  });

  it("translates multiple backend password errors individually", async () => {
    vi.mocked(signup).mockRejectedValueOnce(
      new ApiError(400, {
        password: ["This password is too common.", "The password is too similar to the username."],
      }),
    );

    renderSignupPage();

    fillSignupForm();
    fireEvent.click(screen.getByRole("button", { name: "Signup" }));

    expect(await screen.findByText("Password is too common")).toBeInTheDocument();
    expect(screen.getByText("The password is too similar to the username.")).toBeInTheDocument();
  });
});
