export type BrandPalette = {
  brand: string;
  brandForeground: string;
  brandSoft: string;
  brandSubtle: string;
};

export type BrandCssVariables = {
  "--brand": string;
  "--brand-foreground": string;
  "--brand-soft": string;
  "--brand-subtle": string;
};

export const FALLBACK_STORE_SLUG = "chirgo";

export const STORE_BRAND_PALETTES: Record<string, BrandPalette> = {
  [FALLBACK_STORE_SLUG]: {
    brand: "#8999c6",
    brandForeground: "#000000",
    brandSoft: "#eaedf5",
    brandSubtle: "#f8f9fc",
  },
};

export function brandPaletteFor(store: string): BrandPalette {
  if (Object.hasOwn(STORE_BRAND_PALETTES, store)) {
    return STORE_BRAND_PALETTES[store]!;
  }
  return STORE_BRAND_PALETTES[FALLBACK_STORE_SLUG]!;
}

export function brandCssVariables(store: string): BrandCssVariables {
  const palette = brandPaletteFor(store);
  return {
    "--brand": palette.brand,
    "--brand-foreground": palette.brandForeground,
    "--brand-soft": palette.brandSoft,
    "--brand-subtle": palette.brandSubtle,
  };
}
