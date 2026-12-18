import { PermissionGate } from "@/features/auth/organisms/permission-gate";
import { NewCategoryForm } from "@/features/categories/organisms/new-category-form";

export default async function NewCategoryPage({
  params,
}: {
  params: Promise<{ store: string }>;
}) {
  const { store } = await params;

  return (
    <PermissionGate store={store} permission="catalog.manage_categories">
      <NewCategoryForm store={store} />
    </PermissionGate>
  );
}
