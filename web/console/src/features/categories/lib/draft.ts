import type {
  LabelFormatEnum,
  ShapeEnum,
  StaffAttributeDefinition,
  StaffCategoryCreate,
  StaffOption,
  StaffOptionValue,
} from "@commerce-platform/api-client";

export const ATTRIBUTE_TYPES = [
  "text",
  "number",
  "boolean",
  "choice",
] as const;

export type AttributeType = (typeof ATTRIBUTE_TYPES)[number];

export type CategoryOptionValueDraft = {
  key: string;
  code: string;
  label: string;
  pieces: string;
  widthCm: string;
  heightCm: string;
};

export type CategoryOptionDraft = {
  key: string;
  code: string;
  label: string;
  values: CategoryOptionValueDraft[];
};

export type CategoryAttributeDraft = {
  key: string;
  code: string;
  label: string;
  type: AttributeType;
  choices: string;
  required: boolean;
};

export type CategoryDraft = {
  name: string;
  section: string;
  skuCode: string;
  shape: ShapeEnum;
  labelFormat: LabelFormatEnum;
  options: CategoryOptionDraft[];
  attributes: CategoryAttributeDraft[];
};

export type CategoryIssueCode =
  | "nameRequired"
  | "sectionRequired"
  | "skuCodeInvalid"
  | "optionCodeRequired"
  | "optionLabelRequired"
  | "optionCodeDuplicate"
  | "optionValuesRequired"
  | "valueCodeRequired"
  | "valueLabelRequired"
  | "valueCodeDuplicate"
  | "mixInPresentation"
  | "mixMultipleOptions"
  | "piecesRequired"
  | "piecesPositive"
  | "piecePresentationOne"
  | "widthRequired"
  | "widthPositive"
  | "heightRequired"
  | "heightPositive"
  | "attributeCodeRequired"
  | "attributeLabelRequired"
  | "attributeCodeDuplicate"
  | "attributeChoicesRequired";

export type CategoryIssue = {
  code: CategoryIssueCode;
  option?: number;
  value?: number;
  attribute?: number;
};

let draftKey = 0;

export function nextDraftKey(): string {
  draftKey += 1;
  return `category-draft-${draftKey}`;
}

export function optionKind(code: string): "presentation" | "size" | "other" {
  const normalized = code.trim().toLowerCase();
  if (normalized === "presentation") {
    return "presentation";
  }
  if (normalized === "size") {
    return "size";
  }
  return "other";
}

function isMixCode(code: string): boolean {
  return code.trim().toUpperCase() === "MIX";
}

export function newOptionValueDraft(
  overrides: Partial<CategoryOptionValueDraft> = {},
): CategoryOptionValueDraft {
  return {
    key: nextDraftKey(),
    code: "",
    label: "",
    pieces: "",
    widthCm: "",
    heightCm: "",
    ...overrides,
  };
}

export function newOptionDraft(): CategoryOptionDraft {
  return {
    key: nextDraftKey(),
    code: "",
    label: "",
    values: [newOptionValueDraft()],
  };
}

export function newAttributeDraft(
  overrides: Partial<CategoryAttributeDraft> = {},
): CategoryAttributeDraft {
  return {
    key: nextDraftKey(),
    code: "",
    label: "",
    type: "text",
    choices: "",
    required: false,
    ...overrides,
  };
}

export function emptyCategoryDraft(): CategoryDraft {
  return {
    name: "",
    section: "",
    skuCode: "",
    shape: "rectangle",
    labelFormat: "standard_2x1",
    options: [],
    attributes: [],
  };
}

export function optionHasMix(option: CategoryOptionDraft): boolean {
  return option.values.some((value) => isMixCode(value.code));
}

export function mixOwnerIndex(options: CategoryOptionDraft[]): number {
  return options.findIndex(
    (option) =>
      optionKind(option.code) !== "presentation" && optionHasMix(option),
  );
}

export function exampleSku(
  skuCode: string,
  options: CategoryOptionDraft[],
): string {
  const prefix = skuCode.trim().toUpperCase() || "SKU";
  const valueCodes = options
    .map((option) => option.values[0]?.code.trim().toUpperCase() ?? "")
    .filter((code) => code.length > 0);
  return [prefix, "00001", ...valueCodes].join("-");
}

export function parseChoices(raw: string): string[] {
  return raw
    .split(",")
    .map((choice) => choice.trim())
    .filter((choice) => choice.length > 0);
}

function isPositiveInteger(value: string): boolean {
  const trimmed = value.trim();
  return /^\d+$/.test(trimmed) && Number(trimmed) > 0;
}

function isPositiveNumber(value: string): boolean {
  const trimmed = value.trim();
  if (trimmed.length === 0) {
    return false;
  }
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) && parsed > 0;
}

export function validateCategoryDraft(draft: CategoryDraft): CategoryIssue[] {
  const issues: CategoryIssue[] = [];

  if (draft.name.trim().length === 0) {
    issues.push({ code: "nameRequired" });
  }
  if (draft.section.trim().length === 0) {
    issues.push({ code: "sectionRequired" });
  }
  if (!/^[A-Z]{3}$/.test(draft.skuCode.trim().toUpperCase())) {
    issues.push({ code: "skuCodeInvalid" });
  }

  const seenOptionCodes = new Set<string>();
  const mixOptions: number[] = [];

  draft.options.forEach((option, optionIndex) => {
    const optionCode = option.code.trim();
    const kind = optionKind(optionCode);
    if (optionCode.length === 0) {
      issues.push({ code: "optionCodeRequired", option: optionIndex });
    } else if (seenOptionCodes.has(optionCode)) {
      issues.push({ code: "optionCodeDuplicate", option: optionIndex });
    } else {
      seenOptionCodes.add(optionCode);
    }

    if (option.label.trim().length === 0) {
      issues.push({ code: "optionLabelRequired", option: optionIndex });
    }

    if (option.values.length === 0) {
      issues.push({ code: "optionValuesRequired", option: optionIndex });
    }

    const seenValueCodes = new Set<string>();
    let optionUsesMix = false;

    option.values.forEach((value, valueIndex) => {
      const valueCode = value.code.trim();
      const normalizedCode = valueCode.toUpperCase();
      if (valueCode.length === 0) {
        issues.push({
          code: "valueCodeRequired",
          option: optionIndex,
          value: valueIndex,
        });
      } else if (seenValueCodes.has(valueCode)) {
        issues.push({
          code: "valueCodeDuplicate",
          option: optionIndex,
          value: valueIndex,
        });
      } else {
        seenValueCodes.add(valueCode);
      }

      if (value.label.trim().length === 0) {
        issues.push({
          code: "valueLabelRequired",
          option: optionIndex,
          value: valueIndex,
        });
      }

      if (kind === "presentation") {
        if (normalizedCode === "MIX") {
          issues.push({
            code: "mixInPresentation",
            option: optionIndex,
            value: valueIndex,
          });
        }
        if (value.pieces.trim().length === 0) {
          issues.push({
            code: "piecesRequired",
            option: optionIndex,
            value: valueIndex,
          });
        } else if (!isPositiveInteger(value.pieces)) {
          issues.push({
            code: "piecesPositive",
            option: optionIndex,
            value: valueIndex,
          });
        } else if (
          normalizedCode === "PZA" &&
          Number(value.pieces.trim()) !== 1
        ) {
          issues.push({
            code: "piecePresentationOne",
            option: optionIndex,
            value: valueIndex,
          });
        }
      }

      if (kind === "size") {
        if (value.widthCm.trim().length === 0) {
          issues.push({
            code: "widthRequired",
            option: optionIndex,
            value: valueIndex,
          });
        } else if (!isPositiveNumber(value.widthCm)) {
          issues.push({
            code: "widthPositive",
            option: optionIndex,
            value: valueIndex,
          });
        }
        if (value.heightCm.trim().length === 0) {
          issues.push({
            code: "heightRequired",
            option: optionIndex,
            value: valueIndex,
          });
        } else if (!isPositiveNumber(value.heightCm)) {
          issues.push({
            code: "heightPositive",
            option: optionIndex,
            value: valueIndex,
          });
        }
      }

      if (kind !== "presentation" && normalizedCode === "MIX") {
        optionUsesMix = true;
      }
    });

    if (optionUsesMix) {
      mixOptions.push(optionIndex);
    }
  });

  if (mixOptions.length > 1) {
    for (const optionIndex of mixOptions.slice(1)) {
      issues.push({ code: "mixMultipleOptions", option: optionIndex });
    }
  }

  const seenAttributeCodes = new Set<string>();
  draft.attributes.forEach((attribute, attributeIndex) => {
    const attributeCode = attribute.code.trim();
    if (attributeCode.length === 0) {
      issues.push({
        code: "attributeCodeRequired",
        attribute: attributeIndex,
      });
    } else if (seenAttributeCodes.has(attributeCode)) {
      issues.push({
        code: "attributeCodeDuplicate",
        attribute: attributeIndex,
      });
    } else {
      seenAttributeCodes.add(attributeCode);
    }
    if (attribute.label.trim().length === 0) {
      issues.push({
        code: "attributeLabelRequired",
        attribute: attributeIndex,
      });
    }
    if (
      attribute.type === "choice" &&
      parseChoices(attribute.choices).length === 0
    ) {
      issues.push({
        code: "attributeChoicesRequired",
        attribute: attributeIndex,
      });
    }
  });

  return issues;
}

export function toCategoryCreatePayload(
  draft: CategoryDraft,
): StaffCategoryCreate {
  const options: StaffOption[] = draft.options.map((option) => {
    const kind = optionKind(option.code);
    const values: StaffOptionValue[] = option.values.map((value) => {
      const base: StaffOptionValue = {
        code: value.code.trim(),
        label: value.label.trim(),
      };
      if (kind === "presentation") {
        base.pieces = Number(value.pieces);
      }
      if (kind === "size") {
        base.width_cm = Number(value.widthCm);
        base.height_cm = Number(value.heightCm);
      }
      return base;
    });
    return {
      code: option.code.trim(),
      label: option.label.trim(),
      values,
    };
  });

  const attributes: StaffAttributeDefinition[] = draft.attributes.map(
    (attribute) => ({
      code: attribute.code.trim(),
      label: attribute.label.trim(),
      type: attribute.type,
      choices:
        attribute.type === "choice" ? parseChoices(attribute.choices) : [],
      required: attribute.required,
    }),
  );

  return {
    name: draft.name.trim(),
    section: draft.section.trim(),
    sku_code: draft.skuCode.trim().toUpperCase(),
    shape: draft.shape,
    label_format: draft.labelFormat,
    options,
    attributes,
  };
}
