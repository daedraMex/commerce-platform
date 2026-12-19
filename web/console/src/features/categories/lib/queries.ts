import { getApiV1StaffCategoriesListQueryKey } from "@commerce-platform/api-client";

export function categoriesQueryKey(store: string) {
  return [...getApiV1StaffCategoriesListQueryKey(), store] as const;
}
