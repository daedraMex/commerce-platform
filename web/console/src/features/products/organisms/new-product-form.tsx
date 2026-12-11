"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { ArrowLeft, Plus, Trash2 } from "lucide-react";

import {
  useApiV1StaffCategoriesList,
  useApiV1StaffProductsCreate,
  useApiV1StaffSuppliersList,
  type StaffCategory,
  type StaffSupplier,
} from "@commerce-platform/api-client";

import { Button } from "@/components/atoms/button";
import { storeHref } from "@/lib/store-path";
import {
  attributesPayload,
  defaultAttributes,
  newVariantDraft,
  optionValueLabel,
  type AttributeDraft,
  type VariantDraft,
} from "../lib/draft";
import { problemDetail } from "../lib/problem";
import {
  productsQueryKey,
  staffCategoriesQueryKey,
  staffSuppliersQueryKey,
} from "../lib/queries";

const PLACEHOLDER_SUPPLIER = "Por definir";

type NewProductFormProps = {
  store: string;
};

export function NewProductForm({ store }: NewProductFormProps) {
  const t = useTranslations("ProductForm");
  const categories = useApiV1StaffCategoriesList({
    query: { queryKey: staffCategoriesQueryKey(store) },
  });
  const suppliers = useApiV1StaffSuppliersList({
    query: { queryKey: staffSuppliersQueryKey(store) },
  });

  if (categories.isPending || suppliers.isPending) {
    return (
      <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
        <p className="py-8 text-center text-sm text-foreground/60">
          {t("loading")}
        </p>
      </main>
    );
  }

  if (categories.isError || !categories.data) {
    return (
      <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
        <div className="rounded-lg border border-border p-4 text-center">
          <p className="text-sm text-foreground/70">{t("categoryError")}</p>
          <Button
            variant="outline"
            size="sm"
            className="mt-2"
            onClick={() => categories.refetch()}
          >
            {t("retry")}
          </Button>
        </div>
      </main>
    );
  }

  if (suppliers.isError || !suppliers.data) {
    return (
      <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
        <div className="rounded-lg border border-border p-4 text-center">
          <p className="text-sm text-foreground/70">{t("supplierError")}</p>
          <Button
            variant="outline"
            size="sm"
            className="mt-2"
            onClick={() => suppliers.refetch()}
          >
            {t("retry")}
          </Button>
        </div>
      </main>
    );
  }

  return (
    <NewProductFields
      store={store}
      categories={categories.data}
      suppliers={suppliers.data}
    />
  );
}

type NewProductFieldsProps = {
  store: string;
  categories: StaffCategory[];
  suppliers: StaffSupplier[];
};

function NewProductFields({
  store,
  categories,
  suppliers,
}: NewProductFieldsProps) {
  const t = useTranslations("ProductForm");
  const router = useRouter();
  const queryClient = useQueryClient();
  const create = useApiV1StaffProductsCreate();

  const [categorySlug, setCategorySlug] = React.useState(
    categories[0]?.slug ?? "",
  );
  const selected =
    categories.find((category) => category.slug === categorySlug) ??
    categories[0];
  const [name, setName] = React.useState("");
  const [supplierId, setSupplierId] = React.useState("");
  const [description, setDescription] = React.useState("");
  const [attributes, setAttributes] = React.useState<AttributeDraft>(() =>
    defaultAttributes(selected?.attributes ?? []),
  );
  const [variants, setVariants] = React.useState<VariantDraft[]>(() =>
    selected ? [newVariantDraft(selected.options)] : [],
  );
  const [error, setError] = React.useState<string | null>(null);

  const changeCategory = (slug: string) => {
    const next = categories.find((category) => category.slug === slug);
    setCategorySlug(slug);
    setAttributes(defaultAttributes(next?.attributes ?? []));
    setVariants(next ? [newVariantDraft(next.options)] : []);
  };

  const updateVariant = (key: string, patch: Partial<VariantDraft>) => {
    setVariants((current) =>
      current.map((variant) =>
        variant.key === key ? { ...variant, ...patch } : variant,
      ),
    );
  };

  const setOptionValue = (key: string, code: string, value: string) => {
    setVariants((current) =>
      current.map((variant) =>
        variant.key === key
          ? {
              ...variant,
              optionValues: { ...variant.optionValues, [code]: value },
            }
          : variant,
      ),
    );
  };

  const addVariant = () => {
    if (selected) {
      setVariants((current) => [...current, newVariantDraft(selected.options)]);
    }
  };

  const removeVariant = (key: string) => {
    setVariants((current) =>
      current.length > 1
        ? current.filter((variant) => variant.key !== key)
        : current,
    );
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selected) {
      return;
    }
    setError(null);
    try {
      const product = await create.mutateAsync({
        data: {
          category: selected.slug,
          name: name.trim(),
          description,
          attributes: attributesPayload(selected.attributes, attributes),
          ...(supplierId ? { supplier: Number(supplierId) } : {}),
          variants: variants.map((variant) => ({
            option_values: variant.optionValues,
            price: variant.price,
            ...(variant.cost.trim() ? { cost: variant.cost } : {}),
          })),
        },
      });
      await queryClient.invalidateQueries({
        queryKey: productsQueryKey(store),
      });
      router.push(`${storeHref(store, "photos")}/new?product=${product.id}`);
    } catch (caught) {
      setError(problemDetail(caught) ?? t("saveError"));
    }
  };

  if (!selected) {
    return (
      <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
        <p className="rounded-lg border border-dashed border-border p-4 text-sm text-foreground/60">
          {t("noCategories")}
        </p>
      </main>
    );
  }

  return (
    <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
      <Link
        href={storeHref(store, "products")}
        className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-foreground/70 hover:text-foreground"
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        {t("backToProducts")}
      </Link>

      <h2 className="text-xl font-semibold tracking-tight">{t("newHeading")}</h2>
      <p className="mb-4 text-sm text-foreground/60">{t("newSubtitle")}</p>

      <form onSubmit={submit} className="grid gap-4">
        <label className="grid gap-1 text-sm font-medium">
          {t("category")}
          <select
            className="rounded-lg border border-border bg-background p-2 text-sm"
            value={selected.slug}
            onChange={(event) => changeCategory(event.target.value)}
          >
            {categories.map((category) => (
              <option key={category.slug} value={category.slug}>
                {category.name}
              </option>
            ))}
          </select>
        </label>

        <label className="grid gap-1 text-sm font-medium">
          {t("supplier")}
          <select
            className="rounded-lg border border-border bg-background p-2 text-sm"
            value={supplierId}
            onChange={(event) => setSupplierId(event.target.value)}
          >
            <option value="">{t("supplierDefault")}</option>
            {suppliers
              .filter((supplier) => supplier.name !== PLACEHOLDER_SUPPLIER)
              .map((supplier) => (
                <option key={supplier.id} value={supplier.id}>
                  {supplier.name}
                </option>
              ))}
          </select>
        </label>

        <label className="grid gap-1 text-sm font-medium">
          {t("name")}
          <input
            required
            className="rounded-lg border border-border bg-background p-2 text-sm"
            value={name}
            placeholder={t("namePlaceholder")}
            onChange={(event) => setName(event.target.value)}
          />
        </label>

        <label className="grid gap-1 text-sm font-medium">
          {t("description")}
          <textarea
            className="min-h-20 rounded-lg border border-border bg-background p-2 text-sm"
            value={description}
            placeholder={t("descriptionPlaceholder")}
            onChange={(event) => setDescription(event.target.value)}
          />
        </label>

        {selected.attributes.length > 0 ? (
          <fieldset className="grid gap-2">
            <legend className="text-sm font-semibold">{t("attributes")}</legend>
            {selected.attributes.map((attribute) => (
              <AttributeField
                key={attribute.code}
                definition={attribute}
                value={attributes[attribute.code]}
                onChange={(value) =>
                  setAttributes((current) => ({
                    ...current,
                    [attribute.code]: value,
                  }))
                }
              />
            ))}
          </fieldset>
        ) : null}

        <fieldset className="grid gap-3">
          <legend className="text-sm font-semibold">{t("variants")}</legend>
          <p className="text-xs text-foreground/60">{t("variantsHint")}</p>

          {variants.map((variant, index) => (
            <div
              key={variant.key}
              className="grid gap-2 rounded-lg border border-border p-3"
            >
              <div className="flex items-center justify-between">
                <p className="text-sm font-semibold">
                  {t("variantNumber", { number: index + 1 })}
                </p>
                {variants.length > 1 ? (
                  <button
                    type="button"
                    aria-label={t("removeVariant", { number: index + 1 })}
                    className="inline-flex items-center gap-1 text-xs font-medium text-red-600"
                    onClick={() => removeVariant(variant.key)}
                  >
                    <Trash2 aria-hidden="true" className="size-4" />
                    {t("remove")}
                  </button>
                ) : null}
              </div>

              {selected.options.map((option) => (
                <label
                  key={option.code}
                  className="grid gap-1 text-sm font-medium"
                >
                  {option.label}
                  <select
                    aria-label={`${option.label} ${t("variantNumber", {
                      number: index + 1,
                    })}`}
                    className="rounded-lg border border-border bg-background p-2 text-sm"
                    value={variant.optionValues[option.code] ?? ""}
                    onChange={(event) =>
                      setOptionValue(
                        variant.key,
                        option.code,
                        event.target.value,
                      )
                    }
                  >
                    {option.values.map((value) => (
                      <option key={value.code} value={value.code}>
                        {optionValueLabel({ ...option, values: [value] }, value.code)}
                      </option>
                    ))}
                  </select>
                </label>
              ))}

              <div className="grid grid-cols-2 gap-2">
                <label className="grid gap-1 text-sm font-medium">
                  {t("price")}
                  <input
                    required
                    inputMode="decimal"
                    aria-label={`${t("price")} ${t("variantNumber", {
                      number: index + 1,
                    })}`}
                    className="rounded-lg border border-border bg-background p-2 text-sm"
                    value={variant.price}
                    onChange={(event) =>
                      updateVariant(variant.key, { price: event.target.value })
                    }
                  />
                </label>
                <label className="grid gap-1 text-sm font-medium">
                  {t("cost")}
                  <input
                    inputMode="decimal"
                    aria-label={`${t("cost")} ${t("variantNumber", {
                      number: index + 1,
                    })}`}
                    className="rounded-lg border border-border bg-background p-2 text-sm"
                    value={variant.cost}
                    onChange={(event) =>
                      updateVariant(variant.key, { cost: event.target.value })
                    }
                  />
                </label>
              </div>
              <p className="text-xs text-foreground/50">{t("skuHint")}</p>
            </div>
          ))}

          <Button type="button" variant="outline" size="sm" onClick={addVariant}>
            <Plus aria-hidden="true" className="size-4" />
            {t("addVariant")}
          </Button>
        </fieldset>

        {error ? (
          <p role="alert" className="text-sm text-red-600">
            {error}
          </p>
        ) : null}

        <Button type="submit" disabled={create.isPending}>
          {create.isPending ? t("saving") : t("save")}
        </Button>
      </form>
    </main>
  );
}

type AttributeFieldProps = {
  definition: StaffCategory["attributes"][number];
  value: string | boolean | undefined;
  onChange: (value: string | boolean) => void;
};

function AttributeField({ definition, value, onChange }: AttributeFieldProps) {
  if (definition.type === "boolean") {
    return (
      <label className="flex items-center gap-2 text-sm font-medium">
        <input
          type="checkbox"
          checked={Boolean(value)}
          onChange={(event) => onChange(event.target.checked)}
        />
        {definition.label}
      </label>
    );
  }

  if (definition.type === "choice") {
    return (
      <label className="grid gap-1 text-sm font-medium">
        {definition.label}
        <select
          className="rounded-lg border border-border bg-background p-2 text-sm"
          value={typeof value === "string" ? value : ""}
          onChange={(event) => onChange(event.target.value)}
        >
          {definition.choices.map((choice) => (
            <option key={choice} value={choice}>
              {choice}
            </option>
          ))}
        </select>
      </label>
    );
  }

  return (
    <label className="grid gap-1 text-sm font-medium">
      {definition.label}
      <input
        type={definition.type === "number" ? "number" : "text"}
        className="rounded-lg border border-border bg-background p-2 text-sm"
        value={typeof value === "string" ? value : ""}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}
