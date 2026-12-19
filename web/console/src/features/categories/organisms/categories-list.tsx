"use client";

import * as React from "react";
import { useTranslations } from "next-intl";

import { useApiV1StaffCategoriesList } from "@commerce-platform/api-client";

import { Button } from "@/components/atoms/button";
import { categoriesQueryKey } from "../lib/queries";

type CategoriesListProps = {
  store: string;
  action?: React.ReactNode;
};

export function CategoriesList({ store, action }: CategoriesListProps) {
  const t = useTranslations("Categories");
  const categories = useApiV1StaffCategoriesList({
    query: { queryKey: categoriesQueryKey(store) },
  });

  return (
    <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">
            {t("heading")}
          </h2>
          <p className="text-sm text-foreground/60">{t("subtitle")}</p>
        </div>
        {action}
      </div>

      {categories.isPending ? (
        <p className="py-8 text-center text-sm text-foreground/60">
          {t("loading")}
        </p>
      ) : categories.isError ? (
        <div className="rounded-lg border border-border p-4 text-center">
          <p className="text-sm text-foreground/70">{t("error")}</p>
          <Button
            variant="outline"
            size="sm"
            className="mt-2"
            onClick={() => categories.refetch()}
          >
            {t("retry")}
          </Button>
        </div>
      ) : categories.data.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border py-8 text-center text-sm text-foreground/60">
          {t("empty")}
        </p>
      ) : (
        <ul aria-label={t("resultsLabel")} className="grid gap-2">
          {categories.data.map((category) => (
            <li
              key={category.slug}
              className="rounded-lg border border-border bg-background p-3"
            >
              <div className="flex items-start justify-between gap-2">
                <p className="font-medium">{category.name}</p>
                <span className="shrink-0 rounded bg-foreground/10 px-1.5 py-0.5 font-mono text-xs font-medium">
                  {t("skuPrefix")}: {category.sku_code}
                </span>
              </div>
              {category.options.length > 0 ? (
                <dl className="mt-2 grid gap-1 text-xs text-foreground/70">
                  {category.options.map((option) => (
                    <div key={option.code} className="flex gap-1">
                      <dt className="font-medium">{option.label}:</dt>
                      <dd>
                        {option.values
                          .map((value) => value.label)
                          .join(", ")}
                      </dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <p className="mt-2 text-xs text-foreground/60">
                  {t("noOptions")}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
