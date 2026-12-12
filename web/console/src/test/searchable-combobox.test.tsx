import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SearchableCombobox } from "@/features/products/organisms/new-product-form";

afterEach(cleanup);

beforeEach(() => {
  Object.defineProperty(HTMLElement.prototype, "setPointerCapture", {
    configurable: true,
    value: vi.fn(),
  });
  Object.defineProperty(HTMLElement.prototype, "releasePointerCapture", {
    configurable: true,
    value: vi.fn(),
  });
  Object.defineProperty(HTMLElement.prototype, "hasPointerCapture", {
    configurable: true,
    value: vi.fn(() => true),
  });
  Object.defineProperty(globalThis, "ResizeObserver", {
    configurable: true,
    value: class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  });
  Element.prototype.scrollIntoView = vi.fn();
});

function renderSupplierCombobox() {
  return render(
    <SearchableCombobox
      id="product-supplier"
      label="Proveedor"
      value=""
      options={[{ value: "1", label: "Novedades Beka" }]}
      placeholder="Por definir"
      searchPlaceholder="Buscar proveedor"
      emptyText="No hay proveedores."
      createLabel={(text) => `Crear «${text}»`}
      onCreate={vi.fn(async () => {})}
      onChange={vi.fn()}
    />,
  );
}

describe("SearchableCombobox", () => {
  it("offers to create the typed supplier even when another option partially matches", async () => {
    renderSupplierCombobox();

    fireEvent.click(screen.getByRole("combobox", { name: "Proveedor" }));
    const input = await screen.findByPlaceholderText("Buscar proveedor");
    fireEvent.change(input, { target: { value: "Beka" } });

    expect(screen.getByText("Novedades Beka")).toBeInTheDocument();
    expect(screen.getByText("Crear «Beka»")).toBeInTheDocument();
  });

  it("does not offer to create a supplier whose name already exists ignoring spacing and case", async () => {
    renderSupplierCombobox();

    fireEvent.click(screen.getByRole("combobox", { name: "Proveedor" }));
    const input = await screen.findByPlaceholderText("Buscar proveedor");
    fireEvent.change(input, { target: { value: "  novedades   BEKA " } });

    expect(screen.queryByText(/Crear/)).not.toBeInTheDocument();
  });
});
