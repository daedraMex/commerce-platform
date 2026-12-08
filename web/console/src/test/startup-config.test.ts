// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@sentry/nextjs", () => ({
  init: vi.fn(),
  captureRequestError: vi.fn(),
}));

import { register } from "@/instrumentation";

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("production startup configuration", () => {
  it("refuses to start when API_BASE_URL is missing", async () => {
    vi.stubEnv("NEXT_RUNTIME", "nodejs");
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NEXT_PHASE", "");
    delete process.env.API_BASE_URL;

    await expect(register()).rejects.toThrow(/API_BASE_URL/);
  });

  it("refuses to start when API_BASE_URL is invalid without logging its value", async () => {
    vi.stubEnv("NEXT_RUNTIME", "nodejs");
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NEXT_PHASE", "");
    vi.stubEnv("API_BASE_URL", "postgres://user:secret@example/db");

    await expect(register()).rejects.toThrow(/API_BASE_URL/);
    await expect(register()).rejects.not.toThrow(/secret/);
  });

  it("starts with a valid API_BASE_URL", async () => {
    vi.stubEnv("NEXT_RUNTIME", "nodejs");
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NEXT_PHASE", "");
    vi.stubEnv("API_BASE_URL", "https://api.berlekgroup.com/");

    await expect(register()).resolves.toBeUndefined();
  });

  it("does not require the variable during the production build phase", async () => {
    vi.stubEnv("NEXT_RUNTIME", "nodejs");
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("NEXT_PHASE", "phase-production-build");
    delete process.env.API_BASE_URL;

    await expect(register()).resolves.toBeUndefined();
  });
});
