
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import MainLayout from "./MainLayout";

vi.mock("react-router", () => ({
  Outlet: () => <div>Child route content</div>,
}));

vi.mock("./Header", () => ({
  default: () => <header>Header content</header>,
}));

vi.mock("./Footer", () => ({
  default: () => <footer>Footer content</footer>,
}));

describe("MainLayout", () => {
  it("renders the header, child route content, and footer", () => {
    render(<MainLayout />);

    expect(screen.getByText("Header content")).toBeInTheDocument();
    expect(screen.getByText("Child route content")).toBeInTheDocument();
    expect(screen.getByText("Footer content")).toBeInTheDocument();
  });
});
