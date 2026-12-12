import { PermissionGate } from "@/features/auth/organisms/permission-gate";
import { ProductsList } from "@/features/products/organisms/products-list";

export default async function ProductsPage({
  params,
}: {
  params: Promise<{ store: string }>;
}) {
  const { store } = await params;

  return (
    <PermissionGate store={store} permission="catalog.manage">
      <ProductsList key={store} store={store} />
    </PermissionGate>
  );
}
