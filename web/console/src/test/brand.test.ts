import { describe, expect, it } from "vitest";

import {
  FALLBACK_STORE_SLUG,
  STORE_BRAND_PALETTES,
  brandCssVariables,
  brandPaletteFor,
} from "@/lib/brand";

const CHIRGO_PALETTE = {
  brand: "#8999c6",
  brandForeground: "#000000",
  brandSoft: "#eaedf5",
  brandSubtle: "#f8f9fc",
};

describe("brand palette", () => {
  it("stores Chirgo Store as the only palette entry", () => {
    expect(FALLBACK_STORE_SLUG).toBe("chirgo");
    expect(Object.keys(STORE_BRAND_PALETTES)).toEqual(["chirgo"]);
    expect(STORE_BRAND_PALETTES.chirgo).toEqual(CHIRGO_PALETTE);
  });

  it("sets the brand variables for an entry in the map", () => {
    expect(brandPaletteFor("chirgo")).toEqual(CHIRGO_PALETTE);
    expect(brandCssVariables("chirgo")).toEqual({
      "--brand": "#8999c6",
      "--brand-foreground": "#000000",
      "--brand-soft": "#eaedf5",
      "--brand-subtle": "#f8f9fc",
    });
  });

  it("uses the palette of a registered store instead of the fallback", () => {
    STORE_BRAND_PALETTES.acme = {
      brand: "#ff0000",
      brandForeground: "#ffffff",
      brandSoft: "#ffe5e5",
      brandSubtle: "#fff5f5",
    };
    try {
      expect(brandPaletteFor("acme")).toEqual(STORE_BRAND_PALETTES.acme);
      expect(brandCssVariables("acme")).toEqual({
        "--brand": "#ff0000",
        "--brand-foreground": "#ffffff",
        "--brand-soft": "#ffe5e5",
        "--brand-subtle": "#fff5f5",
      });
    } finally {
      delete STORE_BRAND_PALETTES.acme;
    }
  });

  it("falls back to Chirgo Store for a store with no palette entry", () => {
    expect(brandPaletteFor("ficticia")).toEqual(brandPaletteFor("chirgo"));
    expect(brandCssVariables("ficticia")).toEqual(
      brandCssVariables("chirgo"),
    );
  });

  it("falls back to Chirgo Store for inherited object keys", () => {
    expect(brandPaletteFor("constructor")).toEqual(brandPaletteFor("chirgo"));
    expect(brandCssVariables("constructor")).toEqual(
      brandCssVariables("chirgo"),
    );
  });
});
