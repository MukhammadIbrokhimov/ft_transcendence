import { afterEach, describe, expect, it, vi } from "vitest";

import { getCurrentUser } from "./auth";

describe("getCurrentUser", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("treats only a 204 response as an unauthenticated session", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ status: 204, ok: true })
      .mockResolvedValueOnce({
        status: 200,
        ok: true,
        json: async () => null,
      });
    vi.stubGlobal("fetch", fetchMock);

    await expect(getCurrentUser()).resolves.toBeNull();
    await expect(getCurrentUser()).rejects.toThrow("The current-user response was empty.");
  });
});
