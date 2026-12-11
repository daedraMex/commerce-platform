import { expect, test } from "@playwright/test";

import { VALID_EMAIL, VALID_PASSWORD } from "../src/mocks/handlers";

async function attachScreenshot(
  page: import("@playwright/test").Page,
  testInfo: import("@playwright/test").TestInfo,
  name: string,
) {
  await testInfo.attach(name, {
    body: await page.screenshot({ fullPage: true }),
    contentType: "image/png",
  });
}

async function signIn(page: import("@playwright/test").Page) {
  await page.goto("/sign-in?next=%2Fanime");
  await page.getByLabel("Correo electrónico").fill(VALID_EMAIL);
  await page.getByLabel("Contraseña").fill(VALID_PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/anime$/);
}

async function openProducts(page: import("@playwright/test").Page) {
  await page.getByRole("link", { name: "Productos" }).click();
  await expect(page).toHaveURL(/\/anime\/products$/);
}

async function chooseOption(
  page: import("@playwright/test").Page,
  combobox: string,
  option: string,
) {
  await page.getByLabel(combobox).click();
  await page.getByRole("option", { name: option }).click();
}

test("creates a product with a piece and a mixed pack in one phone-first pass", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await openProducts(page);

  await page.getByRole("link", { name: "Nuevo producto" }).click();
  await expect(page).toHaveURL(/\/anime\/products\/new$/);
  await expect(
    page.getByRole("heading", { name: "Nuevo producto", level: 2 }),
  ).toBeVisible();

  await chooseOption(page, "Categoría", "Llavero Demon Slayer");
  await page.getByLabel("Nombre").fill("Llavero Tanjiro");

  await page.getByLabel("Presentación Variante 1").selectOption("PZA");
  await page.getByLabel("Personaje Variante 1").selectOption("TANJIRO");
  await page.getByLabel("Precio Variante 1").fill("25.00");
  await page.getByLabel("Costo Variante 1").fill("10.00");

  await page.getByRole("button", { name: "Agregar variante" }).click();
  await page.getByLabel("Presentación Variante 2").selectOption("MDC");
  await page.getByLabel("Personaje Variante 2").selectOption("MIX");
  await page.getByLabel("Precio Variante 2").fill("120.00");
  await page.getByLabel("Costo Variante 2").fill("60.00");

  await attachScreenshot(page, testInfo, "product-entry-new.png");

  await page
    .getByRole("button", { name: "Guardar y tomar fotos" })
    .press("Enter");

  await expect(page).toHaveURL(/\/anime\/photos\/new\?product=\d+$/);
  await expect(
    page.getByRole("heading", { name: "Llavero Tanjiro" }),
  ).toBeVisible();
  await attachScreenshot(page, testInfo, "product-entry-photo-flow.png");
});

test("creates a product with a chosen supplier", async ({ page }, testInfo) => {
  await signIn(page);
  await openProducts(page);

  await page.getByRole("link", { name: "Nuevo producto" }).click();
  await expect(page).toHaveURL(/\/anime\/products\/new$/);

  await chooseOption(page, "Categoría", "Llavero Demon Slayer");
  await chooseOption(page, "Proveedor", "Beka");
  await page.getByLabel("Nombre").fill("Llavero Beka");
  await page.getByLabel("Precio Variante 1").fill("25.00");
  await attachScreenshot(page, testInfo, "product-entry-supplier.png");

  await page
    .getByRole("button", { name: "Guardar y tomar fotos" })
    .press("Enter");

  await expect(page).toHaveURL(/\/anime\/photos\/new\?product=\d+$/);
  const productId = new URL(page.url()).searchParams.get("product");

  await page.goto(`/anime/products/${productId}`);
  await expect(page.getByText("Proveedor: Beka")).toBeVisible();
  await attachScreenshot(page, testInfo, "product-entry-supplier-detail.png");
});

test("creates and selects a supplier typed in the combobox", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await openProducts(page);

  await page.getByRole("link", { name: "Nuevo producto" }).click();
  await expect(page).toHaveURL(/\/anime\/products\/new$/);

  await chooseOption(page, "Categoría", "Llavero Demon Slayer");
  await page.getByLabel("Proveedor").click();
  await page.getByPlaceholder("Buscar proveedor").fill("Proveedor Nuevo");
  await page.getByRole("option", { name: "Crear «Proveedor Nuevo»" }).click();
  await expect(page.getByLabel("Proveedor")).toContainText("Proveedor Nuevo");

  await page.getByLabel("Nombre").fill("Llavero Proveedor Nuevo");
  await page.getByLabel("Precio Variante 1").fill("30.00");
  await attachScreenshot(page, testInfo, "product-entry-supplier-created.png");

  await page
    .getByRole("button", { name: "Guardar y tomar fotos" })
    .press("Enter");

  await expect(page).toHaveURL(/\/anime\/photos\/new\?product=\d+$/);
  const productId = new URL(page.url()).searchParams.get("product");

  await page.goto(`/anime/products/${productId}`);
  await expect(page.getByText("Proveedor: Proveedor Nuevo")).toBeVisible();
});

test("edits a product, adds a variant and deactivates a variant", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await openProducts(page);

  await page.getByRole("link", { name: /Frazada Térmica/ }).click();
  await expect(page).toHaveURL(/\/anime\/products\/12$/);
  await page.getByRole("link", { name: "Editar" }).click();
  await expect(page).toHaveURL(/\/anime\/products\/12\/edit$/);
  await expect(
    page.getByRole("heading", { name: "Editar producto", level: 2 }),
  ).toBeVisible();

  await page.getByLabel("Nombre").fill("Frazada Térmica Azul");
  await page.getByLabel("Precio FRZ-00001-MAT").fill("520.00");
  await attachScreenshot(page, testInfo, "product-entry-edit.png");

  await page
    .getByRole("button", { name: "Guardar cambios" })
    .press("Enter");
  await expect(page.getByRole("status")).toHaveText("Cambios guardados.");
  await expect(page.getByText("FRZ-00001-MAT")).toBeVisible();

  await page.getByLabel("Tamaño variante nueva").selectOption("KING");
  await page.getByLabel("Precio variante nueva").fill("620.00");
  await page
    .getByRole("button", { name: "Agregar variante" })
    .press("Enter");
  await expect(page.getByRole("status")).toHaveText("Variante agregada.");
  await expect(page.getByText("FRZ-00001-KING")).toBeVisible();
  await attachScreenshot(page, testInfo, "product-entry-variant-added.png");

  await page
    .getByRole("button", { name: "Desactivar variante" })
    .first()
    .press("Enter");
  await expect(page.getByRole("status")).toHaveText("Variante desactivada.");
  await expect(page.getByText("FRZ-00001-IND")).toHaveCount(0);
  await expect(
    page.getByRole("link", { name: "Tomar foto" }).first(),
  ).toHaveAttribute("href", /variant=\d+$/);
  await attachScreenshot(
    page,
    testInfo,
    "product-entry-variant-deactivated.png",
  );
});
