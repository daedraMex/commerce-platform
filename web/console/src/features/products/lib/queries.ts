import {
  getApiV1StaffCategoriesListQueryKey,
  getApiV1StaffProductsListQueryKey,
  getApiV1StaffProductsRetrieveQueryKey,
  type ApiV1StaffProductsListParams,
  type ApiV1StaffProductsRetrieveParams,
} from "@commerce-platform/api-client";

export function staffCategoriesQueryKey(store: string) {
  return [...getApiV1StaffCategoriesListQueryKey(), store] as const;
}

export function productsQueryKey(
  store: string,
  params?: ApiV1StaffProductsListParams,
) {
  return [...getApiV1StaffProductsListQueryKey(params), store] as const;
}

export function productQueryKey(
  store: string,
  productId: number,
  params?: ApiV1StaffProductsRetrieveParams,
) {
  return [
    ...getApiV1StaffProductsRetrieveQueryKey(productId, params),
    store,
  ] as const;
}
