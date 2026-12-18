import { PermissionGate } from "@/features/auth/organisms/permission-gate";

import { CategoriesView } from "./categories-view";

export default async function CategoriesPage({
  params,
}: {
  params: Promise<{ store: string }>;
}) {
  const { store } = await params;

  return (
    <PermissionGate store={store} permission="catalog.manage">
      <CategoriesView store={store} />
    </PermissionGate>
  );
}
