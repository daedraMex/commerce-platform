"use client";

import * as React from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { keepPreviousData, useQueryClient } from "@tanstack/react-query";
import { ImageOff, Plus } from "lucide-react";

import {
  useApiV1StaffProductsList,
  useApiV1StaffProductsPublishCreate,
} from "@commerce-platform/api-client";

import { Button } from "@/components/atoms/button";
import { storeHref } from "@/lib/store-path";
import { problemDetail } from "../lib/problem";
import { productsQueryKey } from "../lib/queries";
import { toProductListItem } from "../types";

const PAGE_SIZE = 20;

type ProductsListProps = {
  store: string;
};

export function ProductsList({ store }: ProductsListProps) {
  const t = useTranslations("Products");
  const queryClient = useQueryClient();
  const publish = useApiV1StaffProductsPublishCreate();
  const [page, setPage] = React.useState(1);
  const [selected, setSelected] = React.useState<Set<number>>(() => new Set());
  const [message, setMessage] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);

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

  const goToPage = (update: (current: number) => number) => {
    setSelected(new Set());
    setMessage(null);
    setError(null);
    setPage(update);
  };

  const toggleSelected = (productId: number) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(productId)) {
        next.delete(productId);
      } else {
        next.add(productId);
      }
      return next;
    });
  };

  const runPublish = async (isPublished: boolean) => {
    setError(null);
    setMessage(null);
    try {
      await publish.mutateAsync({
        data: { product_ids: [...selected], is_published: isPublished },
      });
      await queryClient.invalidateQueries({
        queryKey: productsQueryKey(store, params),
      });
      setSelected(new Set());
      setMessage(isPublished ? t("publishSuccess") : t("unpublishSuccess"));
    } catch (caught) {
      setError(problemDetail(caught) ?? t("publishError"));
    }
  };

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

          {message ? (
            <p role="status" className="mb-2 text-sm text-primary">
              {message}
            </p>
          ) : null}
          {error ? (
            <p role="alert" className="mb-2 text-sm text-red-600">
              {error}
            </p>
          ) : null}

          {selected.size > 0 ? (
            <div
              role="group"
              aria-label={t("actionsLabel")}
              className="mb-2 flex flex-wrap items-center gap-2 rounded-lg border border-border bg-foreground/5 p-2"
            >
              <p className="text-xs font-medium text-foreground/70">
                {t("selectionCount", { count: selected.size })}
              </p>
              <Button
                size="sm"
                disabled={publish.isPending}
                onClick={() => runPublish(true)}
              >
                {t("publish")}
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={publish.isPending}
                onClick={() => runPublish(false)}
              >
                {t("unpublish")}
              </Button>
            </div>
          ) : null}

          {hasResults ? (
            <ul aria-label={t("resultsLabel")} className="grid gap-2">
              {results.map((product) => {
                const image = product.main_image;
                return (
                  <li key={product.id} className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      aria-label={t("selectProduct", { name: product.name })}
                      checked={selected.has(product.id)}
                      onChange={() => toggleSelected(product.id)}
                       className="self-center size-4 shrink-0"
                    />
                    <Link
                      href={`${storeHref(store, "products")}/${product.id}`}
                      className="flex min-w-0 flex-1 items-center gap-3 rounded-lg border border-border bg-background p-3 transition-colors hover:bg-foreground/5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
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
                        <div className="mt-1 flex flex-wrap items-center gap-1">
                          <span
                            className={
                              product.is_active
                                ? "inline-block rounded bg-primary/15 px-1.5 py-0.5 text-[11px] font-medium text-primary"
                                : "inline-block rounded bg-foreground/10 px-1.5 py-0.5 text-[11px] font-medium text-foreground/60"
                            }
                          >
                            {product.is_active ? t("active") : t("inactive")}
                          </span>
                          <span
                            className={
                              product.is_published
                                ? "inline-block rounded bg-emerald-500/15 px-1.5 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-400"
                                : "inline-block rounded bg-foreground/10 px-1.5 py-0.5 text-[11px] font-medium text-foreground/60"
                            }
                          >
                            {product.is_published
                              ? t("published")
                              : t("unpublished")}
                          </span>
                        </div>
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
              onClick={() => goToPage((current) => Math.max(1, current - 1))}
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
              onClick={() => goToPage((current) => current + 1)}
            >
              {t("next")}
            </Button>
          </nav>
        </>
      )}
    </main>
  );
}
