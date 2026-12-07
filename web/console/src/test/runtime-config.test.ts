// @vitest-environment node
import { afterEach, describe, expect, it } from "vitest";

import { apiBaseUrl } from "@/lib/auth/backend";

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

const original = process.env.API_BASE_URL;

afterEach(() => {
  if (original === undefined) {
    delete process.env.API_BASE_URL;
  } else {
    process.env.API_BASE_URL = original;
  }
});

describe("server runtime configuration", () => {
  it("reads API_BASE_URL on every request instead of at build time", () => {
    process.env.API_BASE_URL = "https://api.staging.example/";
    expect(apiBaseUrl()).toBe("https://api.staging.example");

    process.env.API_BASE_URL = "https://api.example";
    expect(apiBaseUrl()).toBe("https://api.example");
  });

  describe("in production", () => {
    it("fails when API_BASE_URL is unset", () => {
      expect(() => apiBaseUrl({ NODE_ENV: "production" })).toThrow(
        /API_BASE_URL/,
      );
    });

    it("fails when API_BASE_URL is empty or whitespace-only", () => {
      expect(() =>
        apiBaseUrl({ NODE_ENV: "production", API_BASE_URL: "" }),
      ).toThrow(/API_BASE_URL/);
      expect(() =>
        apiBaseUrl({ NODE_ENV: "production", API_BASE_URL: "   " }),
      ).toThrow(/API_BASE_URL/);
    });

    it.each([
      "not a url",
      "ftp://api.example.com",
      "api.example.com",
      "localhost:8000",
      "http://",
    ])("fails when API_BASE_URL is invalid: %s", (value) => {
      expect(() =>
        apiBaseUrl({ NODE_ENV: "production", API_BASE_URL: value }),
      ).toThrow(/API_BASE_URL/);
    });

    it("starts with a valid URL and strips a trailing slash", () => {
      expect(
        apiBaseUrl({
          NODE_ENV: "production",
          API_BASE_URL: "https://api.berlekgroup.com/",
        }),
      ).toBe("https://api.berlekgroup.com");
      expect(
        apiBaseUrl({
          NODE_ENV: "production",
          API_BASE_URL: "https://api.berlekgroup.com",
        }),
      ).toBe("https://api.berlekgroup.com");
    });

    it("keeps the localhost default in the mocked API mode", () => {
      expect(
        apiBaseUrl({
          NODE_ENV: "production",
          NEXT_PUBLIC_API_MOCKING: "enabled",
        }),
      ).toBe(DEFAULT_API_BASE_URL);
    });
  });

  describe("outside production", () => {
    it.each(["development", "test"])(
      "falls back to localhost when API_BASE_URL is unset in %s",
      (nodeEnv) => {
        expect(apiBaseUrl({ NODE_ENV: nodeEnv })).toBe(DEFAULT_API_BASE_URL);
      },
    );

    it("treats empty or whitespace-only as unset", () => {
      expect(
        apiBaseUrl({ NODE_ENV: "development", API_BASE_URL: "" }),
      ).toBe(DEFAULT_API_BASE_URL);
      expect(
        apiBaseUrl({ NODE_ENV: "development", API_BASE_URL: "   " }),
      ).toBe(DEFAULT_API_BASE_URL);
    });

    it("keeps an invalid value instead of failing", () => {
      expect(
        apiBaseUrl({ NODE_ENV: "development", API_BASE_URL: "not a url" }),
      ).toBe("not a url");
    });

    it("strips a trailing slash from a valid value", () => {
      expect(
        apiBaseUrl({
          NODE_ENV: "development",
          API_BASE_URL: "http://127.0.0.1:8000/",
        }),
      ).toBe(DEFAULT_API_BASE_URL);
    });
  });
});
