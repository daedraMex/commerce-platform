"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { ArrowLeft, Camera, Plus } from "lucide-react";

import {
  useApiV1StaffCategoriesList,
  useApiV1StaffProductsPartialUpdate,
  useApiV1StaffProductsRetrieve,
  useApiV1StaffProductsVariantsCreate,
  useApiV1StaffProductsVariantsDeactivateCreate,
  type StaffAttributeDefinition,
  type StaffCategory,
  type StaffProductDetail,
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
  productQueryKey,
  productsQueryKey,
  staffCategoriesQueryKey,
} from "../lib/queries";

type EditProductFormProps = {
  store: string;
  productId: number;
};

export function EditProductForm({ store, productId }: EditProductFormProps) {
  const t = useTranslations("ProductForm");
  const params = React.useMemo(() => ({ include_inactive: true }), []);
  const product = useApiV1StaffProductsRetrieve(productId, params, {
    query: { queryKey: productQueryKey(store, productId, params) },
  });
  const categories = useApiV1StaffCategoriesList({
    query: { queryKey: staffCategoriesQueryKey(store) },
  });

  if (product.isPending || categories.isPending) {
    return (
      <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
        <p className="py-8 text-center text-sm text-foreground/60">
          {t("loading")}
        </p>
      </main>
    );
  }

  if (product.isError || !product.data) {
    return (
      <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
        <div className="rounded-lg border border-border p-4 text-center">
          <p className="text-sm text-foreground/70">{t("detailError")}</p>
          <Button
            variant="outline"
            size="sm"
            className="mt-2"
            onClick={() => product.refetch()}
          >
            {t("retry")}
          </Button>
        </div>
      </main>
    );
  }

  const category = (categories.data ?? []).find(
    (item) => item.slug === product.data?.category.slug,
  );

  return (
    <EditProductFields
      store={store}
      product={product.data}
      category={category}
    />
  );
}

type EditableVariant = {
  id: number;
  sku: string;
  optionValues: Record<string, string>;
  price: string;
  cost: string;
};

type EditProductFieldsProps = {
  store: string;
  product: StaffProductDetail;
  category: StaffCategory | undefined;
};

function attributesDraft(
  definitions: StaffAttributeDefinition[],
  product: StaffProductDetail,
): AttributeDraft {
  const draft = defaultAttributes(definitions);
  for (const attribute of product.attributes) {
    const definition = definitions.find(
      (item) => item.code === attribute.code,
    );
    if (!definition) {
      continue;
    }
    if (definition.type === "boolean") {
      draft[attribute.code] = Boolean(attribute.value);
    } else if (attribute.value !== null && attribute.value !== undefined) {
      draft[attribute.code] = String(attribute.value);
    }
  }
  return draft;
}

function variantDrafts(product: StaffProductDetail): EditableVariant[] {
  return product.variants.map((variant) => ({
    id: variant.id,
    sku: variant.sku,
    optionValues: Object.fromEntries(
      Object.entries(variant.option_values).map(([key, value]) => [
        key,
        String(value),
      ]),
    ),
    price: variant.price,
    cost: variant.cost,
  }));
}

function EditProductFields({ store, product, category }: EditProductFieldsProps) {
  const t = useTranslations("ProductForm");
  const router = useRouter();
  const queryClient = useQueryClient();
  const update = useApiV1StaffProductsPartialUpdate();
  const addVariant = useApiV1StaffProductsVariantsCreate();
  const deactivate = useApiV1StaffProductsVariantsDeactivateCreate();

  const definitions = category?.attributes ?? [];
  const options = category?.options ?? [];

  const [name, setName] = React.useState(product.name);
  const [description, setDescription] = React.useState(product.description);
  const [isActive, setIsActive] = React.useState(product.is_active);
  const [attributes, setAttributes] = React.useState<AttributeDraft>(() =>
    attributesDraft(definitions, product),
  );
  const [variants, setVariants] = React.useState<EditableVariant[]>(() =>
    variantDrafts(product),
  );
  const [newVariant, setNewVariant] = React.useState<VariantDraft>(() =>
    newVariantDraft(options),
  );
  const [message, setMessage] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  const refresh = async () => {
    await Promise.all([
      queryClient.invalidateQueries({
        queryKey: productQueryKey(store, product.id, { include_inactive: true }),
      }),
      queryClient.invalidateQueries({
        queryKey: productsQueryKey(store),
      }),
    ]);
    router.refresh();
  };

  const save = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const updated = await update.mutateAsync({
        id: product.id,
        data: {
          name: name.trim(),
          description,
          is_active: isActive,
          attributes: attributesPayload(definitions, attributes),
          variants: variants.map((variant) => ({
            id: variant.id,
            price: variant.price,
            cost: variant.cost,
          })),
        },
      });
      setVariants(variantDrafts(updated));
      setMessage(t("saved"));
      await refresh();
    } catch (caught) {
      setError(problemDetail(caught) ?? t("saveError"));
    }
  };

  const submitVariant = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setMessage(null);
    try {
      const updated = await addVariant.mutateAsync({
        id: product.id,
        data: {
          option_values: newVariant.optionValues,
          price: newVariant.price,
          ...(newVariant.cost.trim() ? { cost: newVariant.cost } : {}),
        },
      });
      setVariants(variantDrafts(updated));
      setNewVariant(newVariantDraft(options));
      setMessage(t("variantAdded"));
      await refresh();
    } catch (caught) {
      setError(problemDetail(caught) ?? t("saveError"));
    }
  };

  const retire = async (variantId: number) => {
    setError(null);
    setMessage(null);
    try {
      const updated = await deactivate.mutateAsync({
        id: product.id,
        variantId,
      });
      setVariants(variantDrafts(updated));
      setMessage(t("variantDeactivated"));
      await refresh();
    } catch (caught) {
      setError(problemDetail(caught) ?? t("saveError"));
    }
  };

  return (
    <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
      <Link
        href={`${storeHref(store, "products")}/${product.id}`}
        className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-foreground/70 hover:text-foreground"
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        {t("backToProduct")}
      </Link>

      <h2 className="text-xl font-semibold tracking-tight">{t("editHeading")}</h2>
      <p className="mb-4 text-sm text-foreground/60">{t("editSubtitle")}</p>

      <form onSubmit={save} className="grid gap-4">
        <label className="grid gap-1 text-sm font-medium">
          {t("name")}
          <input
            required
            className="rounded-lg border border-border bg-background p-2 text-sm"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </label>

        <label className="grid gap-1 text-sm font-medium">
          {t("description")}
          <textarea
            className="min-h-20 rounded-lg border border-border bg-background p-2 text-sm"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </label>

        <div className="rounded-lg border border-border p-3">
          <p className="text-xs font-medium uppercase tracking-wide text-foreground/50">
            {t("category")}
          </p>
          <p className="text-sm font-medium">{product.category.name}</p>
          <p className="mt-1 text-xs text-foreground/50">
            {t("categoryLocked")}
          </p>
        </div>

        <label className="flex items-center gap-2 text-sm font-medium">
          <input
            type="checkbox"
            checked={isActive}
            onChange={(event) => setIsActive(event.target.checked)}
          />
          {t("active")}
        </label>

        {definitions.length > 0 ? (
          <fieldset className="grid gap-2">
            <legend className="text-sm font-semibold">{t("attributes")}</legend>
            {definitions.map((definition) => (
              <AttributeField
                key={definition.code}
                definition={definition}
                value={attributes[definition.code]}
                onChange={(value) =>
                  setAttributes((current) => ({
                    ...current,
                    [definition.code]: value,
                  }))
                }
              />
            ))}
          </fieldset>
        ) : null}

        <fieldset className="grid gap-3">
          <legend className="text-sm font-semibold">{t("activeVariants")}</legend>
          {variants.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border py-4 text-center text-sm text-foreground/60">
              {t("noVariants")}
            </p>
          ) : (
            variants.map((variant) => (
              <div
                key={variant.id}
                className="grid gap-2 rounded-lg border border-border p-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="text-[11px] font-medium uppercase tracking-wide text-foreground/50">
                      {t("sku")}
                    </p>
                    <p className="truncate font-mono text-sm">{variant.sku}</p>
                  </div>
                  <Button variant="ghost" size="sm" asChild>
                    <Link
                      href={`${storeHref(store, "photos")}/new?product=${product.id}&variant=${variant.id}`}
                    >
                      <Camera aria-hidden="true" className="size-4" />
                      {t("takePhoto")}
                    </Link>
                  </Button>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <label className="grid gap-1 text-sm font-medium">
                    {t("price")}
                    <input
                      required
                      inputMode="decimal"
                      aria-label={`${t("price")} ${variant.sku}`}
                      className="rounded-lg border border-border bg-background p-2 text-sm"
                      value={variant.price}
                      onChange={(event) =>
                        setVariants((current) =>
                          current.map((item) =>
                            item.id === variant.id
                              ? { ...item, price: event.target.value }
                              : item,
                          ),
                        )
                      }
                    />
                  </label>
                  <label className="grid gap-1 text-sm font-medium">
                    {t("cost")}
                    <input
                      inputMode="decimal"
                      aria-label={`${t("cost")} ${variant.sku}`}
                      className="rounded-lg border border-border bg-background p-2 text-sm"
                      value={variant.cost}
                      onChange={(event) =>
                        setVariants((current) =>
                          current.map((item) =>
                            item.id === variant.id
                              ? { ...item, cost: event.target.value }
                              : item,
                          ),
                        )
                      }
                    />
                  </label>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => retire(variant.id)}
                  disabled={deactivate.isPending}
                >
                  {t("deactivate")}
                </Button>
              </div>
            ))
          )}
        </fieldset>

        {message ? (
          <p role="status" className="text-sm text-primary">
            {message}
          </p>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm text-red-600">
            {error}
          </p>
        ) : null}

        <Button type="submit" disabled={update.isPending}>
          {update.isPending ? t("saving") : t("saveChanges")}
        </Button>
      </form>

      <form
        onSubmit={submitVariant}
        className="mt-6 grid gap-2 rounded-lg border border-dashed border-border p-3"
      >
        <h3 className="text-sm font-semibold">{t("addVariantTitle")}</h3>
        <p className="text-xs text-foreground/60">{t("skuHint")}</p>
        {options.map((option) => (
          <label key={option.code} className="grid gap-1 text-sm font-medium">
            {option.label}
            <select
              aria-label={`${option.label} ${t("newVariant")}`}
              className="rounded-lg border border-border bg-background p-2 text-sm"
              value={newVariant.optionValues[option.code] ?? ""}
              onChange={(event) =>
                setNewVariant((current) => ({
                  ...current,
                  optionValues: {
                    ...current.optionValues,
                    [option.code]: event.target.value,
                  },
                }))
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
              aria-label={`${t("price")} ${t("newVariant")}`}
              className="rounded-lg border border-border bg-background p-2 text-sm"
              value={newVariant.price}
              onChange={(event) =>
                setNewVariant((current) => ({
                  ...current,
                  price: event.target.value,
                }))
              }
            />
          </label>
          <label className="grid gap-1 text-sm font-medium">
            {t("cost")}
            <input
              inputMode="decimal"
              aria-label={`${t("cost")} ${t("newVariant")}`}
              className="rounded-lg border border-border bg-background p-2 text-sm"
              value={newVariant.cost}
              onChange={(event) =>
                setNewVariant((current) => ({
                  ...current,
                  cost: event.target.value,
                }))
              }
            />
          </label>
        </div>
        <Button type="submit" variant="outline" disabled={addVariant.isPending}>
          <Plus aria-hidden="true" className="size-4" />
          {addVariant.isPending ? t("saving") : t("addVariant")}
        </Button>
      </form>
    </main>
  );
}

type AttributeFieldProps = {
  definition: StaffAttributeDefinition;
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
