import type {
  ProductImage,
  StaffProduct,
  StaffProductDetail,
  StaffSupplier,
} from "@commerce-platform/api-client";

export type ProductListItem = Omit<StaffProduct, "main_image"> & {
  main_image: ProductImage | null;
};

export type ProductDetail = Omit<
  StaffProductDetail,
  "main_image" | "supplier"
> & {
  main_image: ProductImage | null;
  supplier: StaffSupplier | null;
};

export function toProductListItem(product: StaffProduct): ProductListItem {
  return {
    ...product,
    main_image: (product.main_image ?? null) as ProductImage | null,
  };
}

export function toProductDetail(product: StaffProductDetail): ProductDetail {
  return {
    ...product,
    main_image: (product.main_image ?? null) as ProductImage | null,
  };
}
