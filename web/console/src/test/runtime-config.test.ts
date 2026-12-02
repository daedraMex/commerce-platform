// @vitest-environment node
import { afterEach, describe, expect, it } from "vitest";

import { apiBaseUrl } from "@/lib/auth/backend";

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
});
