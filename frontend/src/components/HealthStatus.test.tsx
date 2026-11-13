import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { HealthStatus } from "./HealthStatus";

describe("HealthStatus", () => {
  it("shows ok when backend and db are healthy", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ status: "ok", db: "ok" }),
      }),
    );
    render(<HealthStatus />);
    expect(await screen.findByText("Backend: ok · DB: ok")).toBeInTheDocument();
  });

  it("shows db error when backend answers 503", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        json: async () => ({ status: "error", db: "error" }),
      }),
    );
    render(<HealthStatus />);
    expect(await screen.findByText("Backend: ok · DB: error")).toBeInTheDocument();
  });

  it("shows unreachable when fetch fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("down")));
    render(<HealthStatus />);
    expect(await screen.findByText("Backend unreachable")).toBeInTheDocument();
  });

  it("requests the relative health endpoint", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue({ ok: true, status: 200, json: async () => ({ status: "ok", db: "ok" }) });
    vi.stubGlobal("fetch", fetchMock);
    render(<HealthStatus />);
    await screen.findByText("Backend: ok · DB: ok");
    expect(fetchMock).toHaveBeenCalledWith("/api/health", expect.anything());
  });
});
