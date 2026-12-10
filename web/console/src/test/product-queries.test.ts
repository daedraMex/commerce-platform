import { describe, expect, it } from "vitest";

import {
  productQueryKey,
  productsQueryKey,
} from "@/features/products/lib/queries";

describe("product query keys", () => {
  it("scopes the staff product queries to the store so cached data cannot leak", () => {
    const params = { include_inactive: true };

    expect(productsQueryKey("anime", params)).not.toEqual(
      productsQueryKey("home", params),
    );
    expect(productsQueryKey("anime", params)).toContain("anime");
    expect(productsQueryKey("anime", params)).not.toContain("home");

    expect(productQueryKey("anime", 12, params)).not.toEqual(
      productQueryKey("home", 12, params),
    );
    expect(productQueryKey("anime", 12, params)).toContain("anime");
  });

  it("keeps the same key for the same store, product and filters", () => {
    const params = { include_inactive: true };

    expect(productsQueryKey("anime", params)).toEqual(
      productsQueryKey("anime", params),
    );
    expect(productQueryKey("anime", 12, params)).toEqual(
      productQueryKey("anime", 12, params),
    );
  });
});
