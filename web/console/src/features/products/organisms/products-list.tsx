"use client";

import * as React from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { keepPreviousData } from "@tanstack/react-query";
import { ImageOff, Plus } from "lucide-react";

import { useApiV1StaffProductsList } from "@commerce-platform/api-client";

import { Button } from "@/components/atoms/button";
import { storeHref } from "@/lib/store-path";
import { productsQueryKey } from "../lib/queries";
import { toProductListItem } from "../types";

const PAGE_SIZE = 100;

type ProductsListProps = {
  store: string;
};

export function ProductsList({ store }: ProductsListProps) {
  const t = useTranslations("Products");
  const [page, setPage] = React.useState(1);

  const params = React.useMemo(
    () => ({ include_inactive: true, page, page_size: PAGE_SIZE }),
    [page],
  );

  const products = useApiV1StaffProductsList(params, {
    query: {
      queryKey: productsQueryKey(store, params),
      placeholderData: keepPreviousData,
    },
  });

  const results = products.data?.results.map(toProductListItem) ?? [];
  const hasResults = results.length > 0;

  return (
    <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">
            {t("heading")}
          </h2>
          <p className="text-sm text-foreground/60">{t("subtitle")}</p>
        </div>
        <Button size="sm" asChild>
          <Link href={`${storeHref(store, "products")}/new`}>
            <Plus aria-hidden="true" className="size-4" />
            {t("newProduct")}
          </Link>
        </Button>
      </div>

      {products.isPending ? (
        <p className="py-8 text-center text-sm text-foreground/60">
          {t("loading")}
        </p>
      ) : products.isError ? (
        <div className="rounded-lg border border-border p-4 text-center">
          <p className="text-sm text-foreground/70">{t("error")}</p>
          <Button
            variant="outline"
            size="sm"
            className="mt-2"
            onClick={() => products.refetch()}
          >
            {t("retry")}
          </Button>
        </div>
      ) : (
        <>
          <div className="mb-2 flex items-center justify-between gap-2">
            <p aria-live="polite" className="text-xs text-foreground/60">
              {t("count", { count: products.data?.count ?? 0 })}
            </p>
            {products.isFetching ? (
              <span className="text-xs text-foreground/40">
                {t("loading")}
              </span>
            ) : null}
          </div>

          {hasResults ? (
            <ul aria-label={t("resultsLabel")} className="grid gap-2">
              {results.map((product) => {
                const image = product.main_image;
                return (
                  <li key={product.id}>
                    <Link
                      href={`${storeHref(store, "products")}/${product.id}`}
                      className="flex items-center gap-3 rounded-lg border border-border bg-background p-3 transition-colors hover:bg-foreground/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                    >
                      <div className="relative size-20 shrink-0 overflow-hidden rounded-md bg-foreground/5">
                        {image ? (
                          // eslint-disable-next-line @next/next/no-img-element -- the media pipeline already sizes the thumbnail and its bucket host is not a next/image remote pattern #185
                          <img
                            src={image.thumbnail_url}
                            alt={image.alt_text || product.name}
                            width={image.width}
                            height={image.height}
                            className="size-full object-cover"
                          />
                        ) : (
                          <div className="flex size-full flex-col items-center justify-center gap-1 text-foreground/40">
                            <ImageOff aria-hidden="true" className="size-5" />
                            <span className="px-1 text-center text-[10px] font-medium leading-tight">
                              {t("noImage")}
                            </span>
                          </div>
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-medium">{product.name}</p>
                        <p className="truncate text-xs text-foreground/60">
                          {product.category.name}
                        </p>
                        <p
                          className={
                            product.is_active
                              ? "mt-1 inline-block rounded bg-accent/15 px-1.5 py-0.5 text-[11px] font-medium text-accent"
                              : "mt-1 inline-block rounded bg-foreground/10 px-1.5 py-0.5 text-[11px] font-medium text-foreground/60"
                          }
                        >
                          {product.is_active ? t("active") : t("inactive")}
                        </p>
                      </div>
                    </Link>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="rounded-lg border border-dashed border-border py-8 text-center text-sm text-foreground/60">
              {t("empty")}
            </p>
          )}

          <nav
            aria-label={t("paginationLabel")}
            className="mt-3 flex items-center justify-between gap-2"
          >
            <Button
              variant="outline"
              size="sm"
              disabled={!products.data?.previous}
              onClick={() => setPage((current) => Math.max(1, current - 1))}
            >
              {t("previous")}
            </Button>
            <span className="text-xs text-foreground/60">
              {t("page", { page })}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={!products.data?.next}
              onClick={() => setPage((current) => current + 1)}
            >
              {t("next")}
            </Button>
          </nav>
        </>
      )}
    </main>
  );
}
