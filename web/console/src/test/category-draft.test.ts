import { describe, expect, it } from "vitest";

import {
  emptyCategoryDraft,
  exampleSku,
  newAttributeDraft,
  newOptionDraft,
  newOptionValueDraft,
  optionHasMix,
  toCategoryCreatePayload,
  validateCategoryDraft,
  type CategoryDraft,
} from "@/features/categories/lib/draft";
import {
  categoriesQueryKey,
  sectionsQueryKey,
} from "@/features/categories/lib/queries";

function option(code: string, label: string, values: ReturnType<typeof newOptionValueDraft>[]) {
  return {
    ...newOptionDraft(),
    code,
    label,
    values,
  };
}

function value(
  code: string,
  label: string,
  overrides: Partial<ReturnType<typeof newOptionValueDraft>> = {},
) {
  return newOptionValueDraft({ code, label, ...overrides });
}

function validDraft(): CategoryDraft {
  return {
    ...emptyCategoryDraft(),
    name: "Llavero Demon Slayer",
    section: "charmy",
    skuCode: "LPE",
    shape: "contour",
    labelFormat: "keychain_tag",
    options: [
      option("presentation", "Presentación", [
        value("PZA", "Pieza", { pieces: "1" }),
        value("MDC", "Media docena", { pieces: "6" }),
      ]),
      option("character", "Personaje", [
        value("GRI", "Gris"),
        value("MIX", "Surtido"),
      ]),
      option("size", "Tamaño", [
        value("S", "Pequeño", { widthCm: "5.5", heightCm: "8" }),
      ]),
    ],
    attributes: [
      newAttributeDraft({
        code: "material",
        label: "Material",
        type: "text",
        required: true,
      }),
      newAttributeDraft({
        code: "finish",
        label: "Acabado",
        type: "choice",
        choices: "Mate, Brillante",
      }),
    ],
  };
}

describe("category draft", () => {
  it("builds the example SKU from the prefix, 00001 and the first value of each option", () => {
    const options = [
      option("presentation", "Presentación", [value("PZA", "Pieza")]),
      option("color", "Color", [value("gri", "Gris"), value("azl", "Azul")]),
      option("empty", "Vacía", [value("", "")]),
    ];

    expect(exampleSku(" lpe ", options)).toBe("LPE-00001-PZA-GRI");
    expect(exampleSku("lpe", [])).toBe("LPE-00001");
    expect(exampleSku("", [])).toBe("SKU-00001");
  });

  it("accepts a valid schema with presentation, size, MIX and choice attributes", () => {
    expect(validateCategoryDraft(validDraft())).toEqual([]);
  });

  it("requires a name, a section and three uppercase letters for the SKU prefix", () => {
    const draft = {
      ...validDraft(),
      name: " ",
      section: " ",
      skuCode: "lp",
    };

    expect(validateCategoryDraft(draft).map((issue) => issue.code)).toEqual([
      "nameRequired",
      "sectionRequired",
      "skuCodeInvalid",
    ]);
  });

  it("rejects empty or duplicate option and value codes", () => {
    const draft = {
      ...validDraft(),
      options: [
        option("color", "Color", [
          value("", "Sin código"),
          value("GRI", "Gris"),
          value("GRI", "Gris repetido"),
        ]),
        option("color", "Color repetido", [value("AZL", "Azul")]),
        option("", "Sin código", []),
      ],
    };

    const codes = validateCategoryDraft(draft).map((issue) => issue.code);

    expect(codes).toContain("valueCodeRequired");
    expect(codes).toContain("valueCodeDuplicate");
    expect(codes).toContain("optionCodeDuplicate");
    expect(codes).toContain("optionCodeRequired");
    expect(codes).toContain("optionValuesRequired");
  });

  it("validates presentation pieces including PZA as one piece", () => {
    const draft = {
      ...validDraft(),
      options: [
        option("presentation", "Presentación", [
          value("PZA", "Pieza", { pieces: "2" }),
          value("MDC", "Media docena", { pieces: "0" }),
          value("DOC", "Docena", { pieces: "" }),
          value("MIX", "Surtido", { pieces: "1" }),
        ]),
      ],
      attributes: [],
    };

    const codes = validateCategoryDraft(draft).map((issue) => issue.code);

    expect(codes).toContain("piecePresentationOne");
    expect(codes).toContain("piecesPositive");
    expect(codes).toContain("piecesRequired");
    expect(codes).toContain("mixInPresentation");
  });

  it("requires positive size dimensions and rejects MIX in more than one option", () => {
    const draft = {
      ...validDraft(),
      options: [
        option("size", "Tamaño", [
          value("S", "Pequeño", { widthCm: "", heightCm: "0" }),
        ]),
        option("color", "Color", [value("MIX", "Surtido")]),
        option("model", "Modelo", [value("MIX", "Surtido")]),
      ],
      attributes: [],
    };

    const codes = validateCategoryDraft(draft).map((issue) => issue.code);

    expect(codes).toContain("widthRequired");
    expect(codes).toContain("heightPositive");
    expect(codes).toContain("mixMultipleOptions");
  });

  it("validates attribute labels and choice lists", () => {
    const draft = {
      ...validDraft(),
      attributes: [
        newAttributeDraft({ code: "material", label: "", type: "text" }),
        newAttributeDraft({
          code: "finish",
          label: "Acabado",
          type: "choice",
          choices: " , ",
        }),
        newAttributeDraft({
          code: "material",
          label: "Material",
          type: "text",
        }),
      ],
    };

    const codes = validateCategoryDraft(draft).map((issue) => issue.code);

    expect(codes).toContain("attributeLabelRequired");
    expect(codes).toContain("attributeChoicesRequired");
    expect(codes).toContain("attributeCodeDuplicate");
  });

  it("builds the API payload with conditional fields only where they belong", () => {
    const draft = validDraft();
    draft.skuCode = "lpe";
    draft.options[2].values[0].pieces = "99";

    const payload = toCategoryCreatePayload(draft);

    expect(payload.section).toBe("charmy");
    expect(payload.sku_code).toBe("LPE");
    expect(payload.shape).toBe("contour");
    expect(payload.label_format).toBe("keychain_tag");
    expect(payload.options?.[0].values[0]).toEqual({
      code: "PZA",
      label: "Pieza",
      pieces: 1,
    });
    expect(payload.options?.[1].values[0]).toEqual({
      code: "GRI",
      label: "Gris",
    });
    expect(payload.options?.[2].values[0]).toEqual({
      code: "S",
      label: "Pequeño",
      width_cm: 5.5,
      height_cm: 8,
    });
    expect(payload.attributes).toEqual([
      {
        code: "material",
        label: "Material",
        type: "text",
        choices: [],
        required: true,
      },
      {
        code: "finish",
        label: "Acabado",
        type: "choice",
        choices: ["Mate", "Brillante"],
        required: false,
      },
    ]);
  });

  it("detects MIX in an option draft", () => {
    expect(
      optionHasMix(option("color", "Color", [value("mix", "Surtido")])),
    ).toBe(true);
    expect(optionHasMix(option("color", "Color", [value("GRI", "Gris")]))).toBe(
      false,
    );
  });

  it("scopes the staff categories and sections cache keys to the store", () => {
    expect(categoriesQueryKey("anime")).not.toEqual(categoriesQueryKey("home"));
    expect(categoriesQueryKey("anime")).toContain("anime");
    expect(sectionsQueryKey("anime")).not.toEqual(sectionsQueryKey("home"));
    expect(sectionsQueryKey("anime")).toContain("anime");
  });
});
