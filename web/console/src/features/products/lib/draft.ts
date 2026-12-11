import type {
  StaffAttributeDefinition,
  StaffOption,
} from "@commerce-platform/api-client";

export type AttributeDraft = Record<string, string | boolean>;

export type VariantDraft = {
  key: string;
  optionValues: Record<string, string>;
  price: string;
  cost: string;
};

let variantKey = 0;

export function nextVariantKey(): string {
  variantKey += 1;
  return `variant-${variantKey}`;
}

export function defaultOptionValues(
  options: StaffOption[],
): Record<string, string> {
  const values: Record<string, string> = {};
  for (const option of options) {
    values[option.code] = option.values[0]?.code ?? "";
  }
  return values;
}

export function newVariantDraft(options: StaffOption[]): VariantDraft {
  return {
    key: nextVariantKey(),
    optionValues: defaultOptionValues(options),
    price: "",
    cost: "",
  };
}

export function defaultAttributes(
  definitions: StaffAttributeDefinition[],
): AttributeDraft {
  const draft: AttributeDraft = {};
  for (const definition of definitions) {
    if (definition.type === "boolean") {
      draft[definition.code] = false;
    } else if (definition.type === "choice") {
      draft[definition.code] = definition.choices[0] ?? "";
    } else if (definition.type === "number") {
      draft[definition.code] = "";
    } else {
      draft[definition.code] = "";
    }
  }
  return draft;
}

export function attributesPayload(
  definitions: StaffAttributeDefinition[],
  draft: AttributeDraft,
): Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  for (const definition of definitions) {
    const value = draft[definition.code];
    if (definition.type === "boolean") {
      payload[definition.code] = Boolean(value);
      continue;
    }
    if (value === undefined || value === "") {
      continue;
    }
    if (definition.type === "number") {
      payload[definition.code] = Number(value);
      continue;
    }
    payload[definition.code] = value;
  }
  return payload;
}

export function optionValueLabel(
  option: StaffOption,
  code: string,
  prefix?: string,
): string {
  const value = option.values.find((item) => item.code === code);
  if (!value) {
    return code;
  }
  const pieces =
    value.pieces && value.pieces > 1 ? ` (${value.pieces} piezas)` : "";
  return `${prefix ? `${prefix}: ` : ""}${value.label}${pieces}`;
}
