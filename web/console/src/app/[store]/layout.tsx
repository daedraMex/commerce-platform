import * as React from "react";

import { StoreQueryScope } from "@/components/providers/store-query-scope";
import { StoreRoute } from "@/components/providers/store-route";
import { SessionGate } from "@/features/auth/organisms/session-gate";
import { brandCssVariables } from "@/lib/brand";

export default async function StoreLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ store: string }>;
}) {
  const { store } = await params;
  const brandStyle = brandCssVariables(store) as React.CSSProperties;

  return (
    <div style={brandStyle} data-brand-store={store}>
      <StoreRoute store={store}>
        <SessionGate store={store}>
          <StoreQueryScope store={store}>{children}</StoreQueryScope>
        </SessionGate>
      </StoreRoute>
    </div>
  );
}
