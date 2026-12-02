// @vitest-environment node
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const consoleRoot = fileURLToPath(new URL("../..", import.meta.url));

const SKIPPED_DIRECTORIES = new Set([
  ".next",
  "blob-report",
  "node_modules",
  "playwright-report",
  "test-results",
]);

const SCANNED_EXTENSIONS = new Set([
  ".cjs",
  ".js",
  ".json",
  ".md",
  ".mjs",
  ".ts",
  ".tsx",
]);

const ALLOWED_PUBLIC_VARIABLES = new Set(["NEXT_PUBLIC_API_MOCKING"]);

function sourceFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const absolute = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      return SKIPPED_DIRECTORIES.has(entry.name) ? [] : sourceFiles(absolute);
    }
    return SCANNED_EXTENSIONS.has(path.extname(entry.name)) ? [absolute] : [];
  });
}

function publicVariables(source: string): string[] {
  return [...source.matchAll(/NEXT_PUBLIC_[A-Z0-9_]+/g)].map((match) => match[0]);
}

describe("the production image has no environment-specific public values", () => {
  it("only allows the test-only NEXT_PUBLIC_API_MOCKING switch", () => {
    const offenders: string[] = [];

    for (const file of sourceFiles(consoleRoot)) {
      const disallowed = publicVariables(readFileSync(file, "utf8")).filter(
        (name) => !ALLOWED_PUBLIC_VARIABLES.has(name),
      );
      if (disallowed.length > 0) {
        offenders.push(
          `${path.relative(consoleRoot, file)}: ${[...new Set(disallowed)].join(", ")}`,
        );
      }
    }

    expect(offenders).toEqual([]);
  });

  it("never bakes a runtime value into the image through a build argument", () => {
    const dockerfile = readFileSync(path.join(consoleRoot, "Dockerfile"), "utf8");

    expect(publicVariables(dockerfile)).toEqual([]);
    expect(dockerfile).not.toMatch(/(?:ARG|ENV)\s+API_BASE_URL/);
  });

  it("never bakes a value into the image through a next.config env key", () => {
    const nextConfig = readFileSync(
      path.join(consoleRoot, "next.config.ts"),
      "utf8",
    );

    expect(nextConfig).not.toMatch(/(?:^|[\s,{])env\s*:/m);
  });
});
