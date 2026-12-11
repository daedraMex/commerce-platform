import { notFound } from "next/navigation";

import { PermissionGate } from "@/features/auth/organisms/permission-gate";
import { EditProductForm } from "@/features/products/organisms/edit-product-form";

export default async function EditProductPage({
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
      <EditProductForm store={store} productId={productId} />
    </PermissionGate>
  );
}
