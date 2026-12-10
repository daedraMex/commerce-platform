import { notFound } from "next/navigation";

import { PermissionGate } from "@/features/auth/organisms/permission-gate";
import { ProductDetail } from "@/features/products/organisms/product-detail";

export default async function ProductDetailPage({
  params,
}: {
  params: Promise<{ store: string; id: string }>;
}) {
  const { store, id } = await params;
  const productId = Number(id);
  if (!Number.isInteger(productId) || productId < 1) {
    notFound();
  }

  return (
    <PermissionGate store={store} permission="catalog.manage">
      <ProductDetail store={store} productId={productId} />
    </PermissionGate>
  );
}
