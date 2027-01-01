import {
  getApiV1StaffCategoriesListQueryKey,
  getApiV1StaffSectionsListQueryKey,
} from "@commerce-platform/api-client";

export function categoriesQueryKey(store: string) {
  return [...getApiV1StaffCategoriesListQueryKey(), store] as const;
}

export function sectionsQueryKey(store: string) {
  return [...getApiV1StaffSectionsListQueryKey(), store] as const;
}
