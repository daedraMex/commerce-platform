import { PermissionGate } from "@/features/auth/organisms/permission-gate";
import { NewProductForm } from "@/features/products/organisms/new-product-form";

export default async function NewProductPage({
  params,
}: {
  params: Promise<{ store: string }>;
}) {
  const { store } = await params;

  return (
    <PermissionGate store={store} permission="catalog.manage">
      <NewProductForm store={store} />
    </PermissionGate>
  );
}
