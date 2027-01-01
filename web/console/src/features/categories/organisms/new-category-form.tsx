"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import {
  AlertTriangle,
  ArrowLeft,
  Plus,
  Trash2,
} from "lucide-react";

import {
  useApiV1StaffCategoriesCreate,
  useApiV1StaffSectionsList,
  type LabelFormatEnum,
  type ShapeEnum,
} from "@commerce-platform/api-client";

import { Button } from "@/components/atoms/button";
import { storeHref } from "@/lib/store-path";
import {
  ATTRIBUTE_TYPES,
  emptyCategoryDraft,
  exampleSku,
  mixOwnerIndex,
  newAttributeDraft,
  newOptionDraft,
  newOptionValueDraft,
  optionHasMix,
  optionKind,
  toCategoryCreatePayload,
  validateCategoryDraft,
  type CategoryAttributeDraft,
  type CategoryDraft,
  type CategoryIssue,
  type CategoryOptionDraft,
  type CategoryOptionValueDraft,
} from "../lib/draft";
import { problemDetail } from "../lib/problem";
import { categoriesQueryKey, sectionsQueryKey } from "../lib/queries";

type NewCategoryFormProps = {
  store: string;
};

function isMixCode(code: string): boolean {
  return code.trim().toUpperCase() === "MIX";
}

export function NewCategoryForm({ store }: NewCategoryFormProps) {
  const t = useTranslations("Categories");
  const router = useRouter();
  const queryClient = useQueryClient();
  const create = useApiV1StaffCategoriesCreate();
  const sections = useApiV1StaffSectionsList({
    query: { queryKey: sectionsQueryKey(store) },
  });
  const activeSections = (sections.data ?? []).filter(
    (section) => section.is_active,
  );
  const [draft, setDraft] = React.useState<CategoryDraft>(() =>
    emptyCategoryDraft(),
  );
  const [showValidation, setShowValidation] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const issues = showValidation ? validateCategoryDraft(draft) : [];
  const mixOwner = mixOwnerIndex(draft.options);
  const issueText = (issue: CategoryIssue) =>
    t(`form.validation.${issue.code}` as never, {
      option: (issue.option ?? 0) + 1,
      value: (issue.value ?? 0) + 1,
      attribute: (issue.attribute ?? 0) + 1,
    } as never);

  const updateOption = (
    key: string,
    patch: Partial<CategoryOptionDraft>,
  ) => {
    setDraft((current) => ({
      ...current,
      options: current.options.map((option) =>
        option.key === key ? { ...option, ...patch } : option,
      ),
    }));
  };

  const updateOptionValue = (
    optionKey: string,
    valueKey: string,
    patch: Partial<CategoryOptionValueDraft>,
  ) => {
    setDraft((current) => ({
      ...current,
      options: current.options.map((option) =>
        option.key === optionKey
          ? {
              ...option,
              values: option.values.map((value) =>
                value.key === valueKey ? { ...value, ...patch } : value,
              ),
            }
          : option,
      ),
    }));
  };

  const addOption = () => {
    setDraft((current) => ({
      ...current,
      options: [...current.options, newOptionDraft()],
    }));
  };

  const removeOption = (key: string) => {
    setDraft((current) => ({
      ...current,
      options: current.options.filter((option) => option.key !== key),
    }));
  };

  const addOptionValue = (optionKey: string) => {
    setDraft((current) => ({
      ...current,
      options: current.options.map((option) =>
        option.key === optionKey
          ? {
              ...option,
              values: [...option.values, newOptionValueDraft()],
            }
          : option,
      ),
    }));
  };

  const removeOptionValue = (optionKey: string, valueKey: string) => {
    setDraft((current) => ({
      ...current,
      options: current.options.map((option) =>
        option.key === optionKey
          ? {
              ...option,
              values: option.values.filter(
                (value) => value.key !== valueKey,
              ),
            }
          : option,
      ),
    }));
  };

  const toggleMix = (optionKey: string, checked: boolean) => {
    setDraft((current) => ({
      ...current,
      options: current.options.map((option) => {
        if (option.key !== optionKey) {
          return option;
        }
        if (checked) {
          return {
            ...option,
            values: [
              ...option.values,
              newOptionValueDraft({
                code: "MIX",
                label: t("form.mixValueLabel"),
              }),
            ],
          };
        }
        return {
          ...option,
          values: option.values.filter(
            (value) => !isMixCode(value.code),
          ),
        };
      }),
    }));
  };

  const updateAttribute = (
    key: string,
    patch: Partial<CategoryAttributeDraft>,
  ) => {
    setDraft((current) => ({
      ...current,
      attributes: current.attributes.map((attribute) =>
        attribute.key === key ? { ...attribute, ...patch } : attribute,
      ),
    }));
  };

  const addAttribute = () => {
    setDraft((current) => ({
      ...current,
      attributes: [...current.attributes, newAttributeDraft()],
    }));
  };

  const removeAttribute = (key: string) => {
    setDraft((current) => ({
      ...current,
      attributes: current.attributes.filter(
        (attribute) => attribute.key !== key,
      ),
    }));
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setShowValidation(true);
    if (validateCategoryDraft(draft).length > 0) {
      return;
    }
    setError(null);
    try {
      await create.mutateAsync({
        data: toCategoryCreatePayload(draft),
      });
      await queryClient.invalidateQueries({
        queryKey: categoriesQueryKey(store),
      });
      router.push(storeHref(store, "categories"));
    } catch (caught) {
      setError(problemDetail(caught) ?? t("form.saveError"));
    }
  };

  return (
    <main data-store={store} className="mx-auto w-full max-w-2xl p-3 sm:p-4">
      <Link
        href={storeHref(store, "categories")}
        className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-foreground/70 hover:text-foreground"
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        {t("backToCategories")}
      </Link>

      <h2 className="text-xl font-semibold tracking-tight">
        {t("form.heading")}
      </h2>
      <p className="mb-4 text-sm text-foreground/60">
        {t("form.subtitle")}
      </p>

      <section
        aria-label={t("form.exampleLabel")}
        className="mb-4 grid gap-2 rounded-lg border border-border bg-foreground/5 p-3"
      >
        <div>
          <p className="text-xs font-medium text-foreground/60">
            {t("form.exampleLabel")}
          </p>
          <p
            data-testid="example-sku"
            aria-live="polite"
            className="break-all font-mono text-base font-semibold"
          >
            {exampleSku(draft.skuCode, draft.options)}
          </p>
        </div>
        <ul
          aria-label={t("form.warningsLabel")}
          className="grid gap-1 text-xs text-foreground/70"
        >
          <li className="flex items-start gap-1.5">
            <AlertTriangle
              aria-hidden="true"
              className="mt-0.5 size-3.5 shrink-0 text-amber-600"
            />
            <span>{t("form.warningSkuLocked")}</span>
          </li>
          <li className="flex items-start gap-1.5">
            <AlertTriangle
              aria-hidden="true"
              className="mt-0.5 size-3.5 shrink-0 text-amber-600"
            />
            <span>{t("form.warningOptionsLocked")}</span>
          </li>
        </ul>
      </section>

      <form onSubmit={submit} noValidate className="grid gap-4">
        <label className="grid gap-1 text-sm font-medium">
          {t("form.name")}
          <input
            required
            className="rounded-lg border border-border bg-background p-2 text-sm"
            value={draft.name}
            placeholder={t("form.namePlaceholder")}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                name: event.target.value,
              }))
            }
          />
        </label>

        <label className="grid gap-1 text-sm font-medium">
          {t("form.section")}
          <select
            required
            aria-label={t("form.section")}
            className="rounded-lg border border-border bg-background p-2 text-sm"
            value={draft.section}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                section: event.target.value,
              }))
            }
          >
            <option value="">{t("form.sectionPlaceholder")}</option>
            {activeSections.map((section) => (
              <option key={section.slug} value={section.slug}>
                {section.name}
              </option>
            ))}
          </select>
        </label>

        <label className="grid gap-1 text-sm font-medium">
          {t("form.skuCode")}
          <input
            required
            maxLength={3}
            className="rounded-lg border border-border bg-background p-2 font-mono text-sm uppercase"
            value={draft.skuCode}
            onChange={(event) =>
              setDraft((current) => ({
                ...current,
                skuCode: event.target.value.toUpperCase(),
              }))
            }
          />
          <span className="text-xs font-normal text-foreground/60">
            {t("form.skuCodeHint")}
          </span>
        </label>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-sm font-medium">
            {t("form.shape")}
            <select
              className="rounded-lg border border-border bg-background p-2 text-sm"
              value={draft.shape}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  shape: event.target.value as ShapeEnum,
                }))
              }
            >
              <option value="rectangle">{t("form.shapeRectangle")}</option>
              <option value="contour">{t("form.shapeContour")}</option>
            </select>
          </label>

          <label className="grid gap-1 text-sm font-medium">
            {t("form.labelFormat")}
            <select
              className="rounded-lg border border-border bg-background p-2 text-sm"
              value={draft.labelFormat}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  labelFormat: event.target.value as LabelFormatEnum,
                }))
              }
            >
              <option value="standard_2x1">
                {t("form.labelFormatStandard")}
              </option>
              <option value="keychain_tag">
                {t("form.labelFormatKeychain")}
              </option>
            </select>
          </label>
        </div>

        <fieldset className="grid gap-3">
          <legend className="text-sm font-semibold">
            {t("form.options")}
          </legend>
          <p className="text-xs text-foreground/60">
            {t("form.optionsHint")}
          </p>

          {draft.options.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border p-3 text-xs text-foreground/60">
              {t("form.noOptions")}
            </p>
          ) : null}

          {draft.options.map((option, optionIndex) => {
            const optionNumber = optionIndex + 1;
            const kind = optionKind(option.code);
            const isPresentation = kind === "presentation";
            const isSize = kind === "size";
            const hasMix = optionHasMix(option);
            const mixDisabled =
              !hasMix &&
              (isPresentation || (mixOwner !== -1 && mixOwner !== optionIndex));

            return (
              <div
                key={option.key}
                className="grid gap-3 rounded-lg border border-border p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-semibold">
                    {t("form.optionNumber", { number: optionNumber })}
                  </p>
                  <button
                    type="button"
                    aria-label={t("form.removeOption", {
                      number: optionNumber,
                    })}
                    className="inline-flex items-center gap-1 text-xs font-medium text-red-600"
                    onClick={() => removeOption(option.key)}
                  >
                    <Trash2 aria-hidden="true" className="size-4" />
                    {t("form.remove")}
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <label className="grid gap-1 text-sm font-medium">
                    {t("form.optionCode", { number: optionNumber })}
                    <input
                      aria-label={t("form.optionCode", {
                        number: optionNumber,
                      })}
                      className="rounded-lg border border-border bg-background p-2 text-sm"
                      value={option.code}
                      onChange={(event) =>
                        updateOption(option.key, {
                          code: event.target.value,
                        })
                      }
                    />
                  </label>
                  <label className="grid gap-1 text-sm font-medium">
                    {t("form.optionLabel", { number: optionNumber })}
                    <input
                      aria-label={t("form.optionLabel", {
                        number: optionNumber,
                      })}
                      className="rounded-lg border border-border bg-background p-2 text-sm"
                      value={option.label}
                      onChange={(event) =>
                        updateOption(option.key, {
                          label: event.target.value,
                        })
                      }
                    />
                  </label>
                </div>

                <div className="grid gap-2">
                  <p className="text-xs font-semibold text-foreground/70">
                    {t("form.values")}
                  </p>
                  {option.values.map((value, valueIndex) => {
                    const valueNumber = valueIndex + 1;
                    return (
                      <div
                        key={value.key}
                        className="grid gap-2 rounded-md border border-border/70 p-2"
                      >
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          <label className="grid gap-1 text-xs font-medium">
                            {t("form.valueCode", {
                              option: optionNumber,
                              value: valueNumber,
                            })}
                            <input
                              aria-label={t("form.valueCode", {
                                option: optionNumber,
                                value: valueNumber,
                              })}
                              className="rounded-lg border border-border bg-background p-2 text-sm"
                              value={value.code}
                              onChange={(event) =>
                                updateOptionValue(option.key, value.key, {
                                  code: event.target.value,
                                })
                              }
                            />
                          </label>
                          <label className="grid gap-1 text-xs font-medium">
                            {t("form.valueLabel", {
                              option: optionNumber,
                              value: valueNumber,
                            })}
                            <input
                              aria-label={t("form.valueLabel", {
                                option: optionNumber,
                                value: valueNumber,
                              })}
                              className="rounded-lg border border-border bg-background p-2 text-sm"
                              value={value.label}
                              onChange={(event) =>
                                updateOptionValue(option.key, value.key, {
                                  label: event.target.value,
                                })
                              }
                            />
                          </label>
                        </div>

                        {isPresentation ? (
                          <label className="grid gap-1 text-xs font-medium">
                            {t("form.pieces")}
                            <input
                              type="number"
                              min={1}
                              step={1}
                              aria-label={t("form.piecesLabel", {
                                option: optionNumber,
                                value: valueNumber,
                              })}
                              className="rounded-lg border border-border bg-background p-2 text-sm"
                              value={value.pieces}
                              onChange={(event) =>
                                updateOptionValue(option.key, value.key, {
                                  pieces: event.target.value,
                                })
                              }
                            />
                          </label>
                        ) : null}

                        {isSize ? (
                          <div className="grid grid-cols-2 gap-2">
                            <label className="grid gap-1 text-xs font-medium">
                              {t("form.widthCm")}
                              <input
                                type="number"
                                min={0}
                                step="0.1"
                                aria-label={t("form.widthLabel", {
                                  option: optionNumber,
                                  value: valueNumber,
                                })}
                                className="rounded-lg border border-border bg-background p-2 text-sm"
                                value={value.widthCm}
                                onChange={(event) =>
                                  updateOptionValue(option.key, value.key, {
                                    widthCm: event.target.value,
                                  })
                                }
                              />
                            </label>
                            <label className="grid gap-1 text-xs font-medium">
                              {t("form.heightCm")}
                              <input
                                type="number"
                                min={0}
                                step="0.1"
                                aria-label={t("form.heightLabel", {
                                  option: optionNumber,
                                  value: valueNumber,
                                })}
                                className="rounded-lg border border-border bg-background p-2 text-sm"
                                value={value.heightCm}
                                onChange={(event) =>
                                  updateOptionValue(option.key, value.key, {
                                    heightCm: event.target.value,
                                  })
                                }
                              />
                            </label>
                          </div>
                        ) : null}

                        {option.values.length > 1 ? (
                          <button
                            type="button"
                            aria-label={t("form.removeValue", {
                              option: optionNumber,
                              value: valueNumber,
                            })}
                            className="inline-flex items-center gap-1 self-start text-xs font-medium text-red-600"
                            onClick={() =>
                              removeOptionValue(option.key, value.key)
                            }
                          >
                            <Trash2 aria-hidden="true" className="size-4" />
                            {t("form.remove")}
                          </button>
                        ) : null}
                      </div>
                    );
                  })}

                  <div className="flex flex-wrap items-center gap-3">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => addOptionValue(option.key)}
                    >
                      <Plus aria-hidden="true" className="size-4" />
                      {t("form.addValue")}
                    </Button>
                    <label className="flex items-center gap-2 text-xs font-medium">
                      <input
                        type="checkbox"
                        aria-label={`${t("form.allowMix")} ${optionNumber}`}
                        checked={hasMix}
                        disabled={mixDisabled}
                        onChange={(event) =>
                          toggleMix(option.key, event.target.checked)
                        }
                      />
                      {t("form.allowMix")}
                    </label>
                  </div>
                  <p className="text-xs text-foreground/50">
                    {t("form.mixHint")}
                  </p>
                </div>
              </div>
            );
          })}

          <Button
            type="button"
            variant="outline"
            size="sm"
            className="self-start"
            onClick={addOption}
          >
            <Plus aria-hidden="true" className="size-4" />
            {t("form.addOption")}
          </Button>
        </fieldset>

        <fieldset className="grid gap-3">
          <legend className="text-sm font-semibold">
            {t("form.attributes")}
          </legend>
          <p className="text-xs text-foreground/60">
            {t("form.attributesHint")}
          </p>

          {draft.attributes.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border p-3 text-xs text-foreground/60">
              {t("form.noAttributes")}
            </p>
          ) : null}

          {draft.attributes.map((attribute, attributeIndex) => {
            const attributeNumber = attributeIndex + 1;
            return (
              <div
                key={attribute.key}
                className="grid gap-2 rounded-lg border border-border p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="text-sm font-semibold">
                    {t("form.attributeNumber", {
                      number: attributeNumber,
                    })}
                  </p>
                  <button
                    type="button"
                    aria-label={t("form.removeAttribute", {
                      number: attributeNumber,
                    })}
                    className="inline-flex items-center gap-1 text-xs font-medium text-red-600"
                    onClick={() => removeAttribute(attribute.key)}
                  >
                    <Trash2 aria-hidden="true" className="size-4" />
                    {t("form.remove")}
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <label className="grid gap-1 text-xs font-medium">
                    {t("form.attributeCode", { number: attributeNumber })}
                    <input
                      aria-label={t("form.attributeCode", {
                        number: attributeNumber,
                      })}
                      className="rounded-lg border border-border bg-background p-2 text-sm"
                      value={attribute.code}
                      onChange={(event) =>
                        updateAttribute(attribute.key, {
                          code: event.target.value,
                        })
                      }
                    />
                  </label>
                  <label className="grid gap-1 text-xs font-medium">
                    {t("form.attributeLabel", { number: attributeNumber })}
                    <input
                      aria-label={t("form.attributeLabel", {
                        number: attributeNumber,
                      })}
                      className="rounded-lg border border-border bg-background p-2 text-sm"
                      value={attribute.label}
                      onChange={(event) =>
                        updateAttribute(attribute.key, {
                          label: event.target.value,
                        })
                      }
                    />
                  </label>
                </div>

                <label className="grid gap-1 text-xs font-medium">
                  {t("form.attributeType", { number: attributeNumber })}
                  <select
                    aria-label={t("form.attributeType", {
                      number: attributeNumber,
                    })}
                    className="rounded-lg border border-border bg-background p-2 text-sm"
                    value={attribute.type}
                    onChange={(event) =>
                      updateAttribute(attribute.key, {
                        type: event.target.value as CategoryAttributeDraft["type"],
                      })
                    }
                  >
                    {ATTRIBUTE_TYPES.map((type) => (
                      <option key={type} value={type}>
                        {t(
                          type === "text"
                            ? "form.typeText"
                            : type === "number"
                              ? "form.typeNumber"
                              : type === "boolean"
                                ? "form.typeBoolean"
                                : "form.typeChoice",
                        )}
                      </option>
                    ))}
                  </select>
                </label>

                {attribute.type === "choice" ? (
                  <label className="grid gap-1 text-xs font-medium">
                    {t("form.attributeChoices", { number: attributeNumber })}
                    <input
                      aria-label={t("form.attributeChoices", {
                        number: attributeNumber,
                      })}
                      className="rounded-lg border border-border bg-background p-2 text-sm"
                      value={attribute.choices}
                      placeholder={t("form.attributeChoicesPlaceholder")}
                      onChange={(event) =>
                        updateAttribute(attribute.key, {
                          choices: event.target.value,
                        })
                      }
                    />
                  </label>
                ) : null}

                <label className="flex items-center gap-2 text-xs font-medium">
                  <input
                    type="checkbox"
                    aria-label={`${t("form.required")} ${attributeNumber}`}
                    checked={attribute.required}
                    onChange={(event) =>
                      updateAttribute(attribute.key, {
                        required: event.target.checked,
                      })
                    }
                  />
                  {t("form.required")}
                </label>
              </div>
            );
          })}

          <Button
            type="button"
            variant="outline"
            size="sm"
            className="self-start"
            onClick={addAttribute}
          >
            <Plus aria-hidden="true" className="size-4" />
            {t("form.addAttribute")}
          </Button>
        </fieldset>

        {issues.length > 0 ? (
          <ul
            role="alert"
            className="grid gap-1 rounded-lg border border-red-500/40 p-3 text-sm text-red-600"
          >
            {issues.map((issue, index) => (
              <li key={`${issue.code}-${index}`}>{issueText(issue)}</li>
            ))}
          </ul>
        ) : null}

        {error ? (
          <p role="alert" className="text-sm text-red-600">
            {error}
          </p>
        ) : null}

        <Button type="submit" disabled={create.isPending}>
          {create.isPending ? t("form.saving") : t("form.save")}
        </Button>
      </form>
    </main>
  );
}
