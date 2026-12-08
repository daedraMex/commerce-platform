// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";

const sentry = vi.hoisted(() => ({
  init: vi.fn(),
  captureRequestError: vi.fn(),
}));

vi.mock("@sentry/nextjs", () => ({
  init: sentry.init,
  captureRequestError: sentry.captureRequestError,
}));

import { SENTRY_DISABLED_MESSAGE, initSentryServer } from "@/lib/observability/sentry";
import { onRequestError } from "@/instrumentation";

const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});

beforeEach(() => {
  sentry.init.mockClear();
  sentry.captureRequestError.mockClear();
  consoleError.mockClear();
});

describe("server-side Sentry", () => {
  it("initialises from runtime environment variables with PII off", () => {
    expect(
      initSentryServer({
        SENTRY_DSN: "https://key@example.test/1",
        SENTRY_ENVIRONMENT: "staging",
        SENTRY_RELEASE: "sha-abc",
      }),
    ).toBe(true);

    expect(sentry.init).toHaveBeenCalledWith(
      expect.objectContaining({
        dsn: "https://key@example.test/1",
        environment: "staging",
        release: "sha-abc",
        dataCollection: expect.objectContaining({
          userInfo: false,
          cookies: false,
          httpHeaders: false,
          httpBodies: [],
          urlQueryParams: false,
        }),
      }),
    );
  });

  it("stays off when no DSN is configured", () => {
    expect(initSentryServer({})).toBe(false);
    expect(sentry.init).not.toHaveBeenCalled();
  });

  it("logs an error once in production when no DSN is configured", () => {
    expect(initSentryServer({ NODE_ENV: "production" })).toBe(false);

    expect(sentry.init).not.toHaveBeenCalled();
    expect(consoleError).toHaveBeenCalledTimes(1);
    expect(consoleError).toHaveBeenCalledWith(SENTRY_DISABLED_MESSAGE);
  });

  it("logs nothing in production when a DSN is configured", () => {
    expect(
      initSentryServer({
        NODE_ENV: "production",
        SENTRY_DSN: "https://key@example.test/1",
      }),
    ).toBe(true);

    expect(consoleError).not.toHaveBeenCalled();
  });

  it("stays quiet in development without a DSN", () => {
    expect(initSentryServer({ NODE_ENV: "development" })).toBe(false);
    expect(consoleError).not.toHaveBeenCalled();
  });

  it("sends server request errors to Sentry", async () => {
    const args = [
      new Error("backend unavailable"),
      { path: "/api/backend/api/v1/me/" },
      { routerKind: "App Router" },
    ] as Parameters<typeof onRequestError>;

    await onRequestError(...args);

    expect(sentry.captureRequestError).toHaveBeenCalledWith(...args);
  });
});
