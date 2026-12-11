"use client";

import * as React from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { ArrowLeft, ImageOff, Pencil } from "lucide-react";

import { useApiV1StaffProductsRetrieve } from "@commerce-platform/api-client";

import { Button } from "@/components/atoms/button";
import { storeHref } from "@/lib/store-path";
import { formatPrice } from "../lib/price";
import { productQueryKey } from "../lib/queries";
import { toProductDetail } from "../types";

type ProductDetailProps = {
  store: string;
  productId: number;
};

export function ProductDetail({ store, productId }: ProductDetailProps) {
  const t = useTranslations("Products");
  const params = React.useMemo(() => ({ include_inactive: true }), []);

  const product = useApiV1StaffProductsRetrieve(productId, params, {
    query: {
      queryKey: productQueryKey(store, productId, params),
    },
  });

  const backLink = (
    <Link
      href={storeHref(store, "products")}
      className="mb-3 inline-flex items-center gap-1 text-sm font-medium text-foreground/70 hover:text-foreground"
    >
      <ArrowLeft aria-hidden="true" className="size-4" />
      {t("backToProducts")}
    </Link>
  );

  if (product.isPending) {
    return (
      <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
        {backLink}
        <p className="py-8 text-center text-sm text-foreground/60">
          {t("detailLoading")}
        </p>
      </main>
    );
  }

  if (product.isError) {
    return (
      <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
        {backLink}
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

  if (!product.data) {
    return (
      <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
        {backLink}
        <p className="py-8 text-center text-sm text-foreground/60">
          {t("detailLoading")}
        </p>
      </main>
    );
  }

  const item = toProductDetail(product.data);
  const image = item.main_image;

  return (
    <main data-store={store} className="mx-auto w-full max-w-md p-3 sm:p-4">
      {backLink}
      <article>
        <div className="relative aspect-square w-full overflow-hidden rounded-lg bg-foreground/5">
          {image ? (
            // eslint-disable-next-line @next/next/no-img-element -- the media pipeline already sizes the image and its bucket host is not a next/image remote pattern #185
            <img
              src={image.medium_url}
              alt={image.alt_text || item.name}
              width={image.width}
              height={image.height}
              className="size-full object-cover"
            />
          ) : (
            <div className="flex size-full flex-col items-center justify-center gap-1 text-foreground/40">
              <ImageOff aria-hidden="true" className="size-8" />
              <span className="text-xs font-medium">{t("noImage")}</span>
            </div>
          )}
        </div>

        <div className="mt-3">
          <div className="flex items-start justify-between gap-2">
            <h2 className="text-xl font-semibold tracking-tight">{item.name}</h2>
            <Button size="sm" variant="outline" asChild>
              <Link href={`${storeHref(store, "products")}/${item.id}/edit`}>
                <Pencil aria-hidden="true" className="size-4" />
                {t("edit")}
              </Link>
            </Button>
          </div>
          <p className="text-sm text-foreground/60">{item.category.name}</p>
          <p className="text-sm text-foreground/70">
            {t("supplierLabel")}: {item.supplier?.name ?? t("supplierDefault")}
          </p>
          <p
            className={
              item.is_active
                ? "mt-1 inline-block rounded bg-accent/15 px-1.5 py-0.5 text-[11px] font-medium text-accent"
                : "mt-1 inline-block rounded bg-foreground/10 px-1.5 py-0.5 text-[11px] font-medium text-foreground/60"
            }
          >
            {item.is_active ? t("active") : t("inactive")}
          </p>
        </div>

        <section aria-label={t("variantsLabel")} className="mt-4">
          <h3 className="mb-2 text-sm font-semibold">{t("variantsLabel")}</h3>
          {item.variants.length > 0 ? (
            <ul className="grid gap-2">
              {item.variants.map((variant) => (
                <li
                  key={variant.sku}
                  className="flex items-center justify-between gap-3 rounded-lg border border-border bg-background p-3"
                >
                  <span className="min-w-0">
                    <span className="block text-[11px] font-medium uppercase tracking-wide text-foreground/50">
                      {t("skuLabel")}
                    </span>
                    <span className="block truncate font-mono text-sm">
                      {variant.sku}
                    </span>
                  </span>
                  <span className="text-right">
                    <span className="block text-[11px] font-medium uppercase tracking-wide text-foreground/50">
                      {t("priceLabel")}
                    </span>
                    <span className="block text-sm font-semibold">
                      {formatPrice(variant.price)}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="rounded-lg border border-dashed border-border py-6 text-center text-sm text-foreground/60">
              {t("variantsEmpty")}
            </p>
          )}
        </section>
      </article>
    </main>
  );
}
