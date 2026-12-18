"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { Plus } from "lucide-react";

import { Button } from "@/components/atoms/button";
import { PermissionGate } from "@/features/auth/organisms/permission-gate";
import { CategoriesList } from "@/features/categories/organisms/categories-list";
import { storeHref } from "@/lib/store-path";

type CategoriesViewProps = {
  store: string;
};

export function CategoriesView({ store }: CategoriesViewProps) {
  const t = useTranslations("Categories");

  return (
    <CategoriesList
      store={store}
      action={
        <PermissionGate
          store={store}
          permission="catalog.manage_categories"
          fallback={null}
          pending={null}
        >
          <Button size="sm" asChild>
            <Link href={`${storeHref(store, "categories")}/new`}>
              <Plus aria-hidden="true" className="size-4" />
              {t("newCategory")}
            </Link>
          </Button>
        </PermissionGate>
      }
    />
  );
}
