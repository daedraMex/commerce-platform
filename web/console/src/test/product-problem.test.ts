import { describe, expect, it } from "vitest";

import { problemDetail } from "@/features/products/lib/problem";

function problemResponse(data: unknown) {
  return { response: { data } };
}

describe("problemDetail", () => {
  it("prefers the field error detail the API sends with the product name", () => {
    expect(
      problemDetail(
        problemResponse({
          type: "about:blank",
          title: "Bad Request",
          status: 400,
          detail: "Validation failed.",
          code: "validation_error",
          errors: [
            {
              field: "is_published",
              code: "invalid",
              detail:
                "A product needs an approved cover before it can be published: Frazada Invierno.",
            },
          ],
        }),
      ),
    ).toBe(
      "A product needs an approved cover before it can be published: Frazada Invierno.",
    );
  });

  it("joins several field error details", () => {
    expect(
      problemDetail(
        problemResponse({
          detail: "Validation failed.",
          errors: [
            { field: "is_published", code: "invalid", detail: "First." },
            { field: "is_published", code: "invalid", detail: "Second." },
          ],
        }),
      ),
    ).toBe("First. Second.");
  });

  it("falls back to the problem detail when there are no field errors", () => {
    expect(
      problemDetail(
        problemResponse({
          detail: "No product matches this id in this store.",
        }),
      ),
    ).toBe("No product matches this id in this store.");
  });

  it("returns null when the error has no problem body", () => {
    expect(problemDetail(new Error("network"))).toBeNull();
    expect(problemDetail(null)).toBeNull();
  });
});
