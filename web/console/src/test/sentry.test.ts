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

import { initSentryServer } from "@/lib/observability/sentry";
import { onRequestError } from "@/instrumentation";

beforeEach(() => {
  sentry.init.mockClear();
  sentry.captureRequestError.mockClear();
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
