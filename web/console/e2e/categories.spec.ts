import { expect, test } from "@playwright/test";

import {
  CATALOG_EMAIL,
  VALID_EMAIL,
  VALID_PASSWORD,
} from "../src/mocks/handlers";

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

async function signIn(page: import("@playwright/test").Page, email: string) {
  await page.goto("/sign-in?next=%2Fanime");
  await page.getByLabel("Correo electrónico").fill(email);
  await page.getByLabel("Contraseña").fill(VALID_PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/anime$/);
}

async function openCategories(page: import("@playwright/test").Page) {
  await page.getByRole("link", { name: "Categorías" }).click();
  await expect(page).toHaveURL(/\/anime\/categories$/);
  await expect(
    page.getByRole("heading", { name: "Categorías", level: 2 }),
  ).toBeVisible();
}

test("lists categories, shows the example SKU and warnings, and creates a category", async ({
  page,
}, testInfo) => {
  await signIn(page, VALID_EMAIL);

  const menu = page.getByRole("navigation", { name: "Menú" });
  await expect(menu.getByRole("link").nth(1)).toHaveText("Productos");
  await expect(menu.getByRole("link").nth(2)).toHaveText("Categorías");

  await openCategories(page);

  const results = page.getByRole("list", { name: "Categorías" });
  await expect(results.getByText("Llavero Demon Slayer")).toBeVisible();
  await expect(results.getByText("Prefijo SKU: LDS")).toBeVisible();
  await expect(results.getByText("Presentación:")).toBeVisible();
  await expect(results.getByText("Pieza, Media docena")).toBeVisible();
  await expect(results.getByText("Frazada")).toBeVisible();
  await expect(results.getByText("Prefijo SKU: FRZ")).toBeVisible();
  await attachScreenshot(page, testInfo, "categories-list.png");

  await page.getByRole("link", { name: "Nueva categoría" }).click();
  await expect(page).toHaveURL(/\/anime\/categories\/new$/);
  await expect(
    page.getByRole("heading", { name: "Nueva categoría", level: 2 }),
  ).toBeVisible();
  await expect(
    page.getByText(
      "El prefijo del SKU nunca cambia porque está impreso en las etiquetas.",
    ),
  ).toBeVisible();
  await expect(
    page.getByText(
      "No se pueden agregar opciones nuevas cuando la categoría ya tiene variantes.",
    ),
  ).toBeVisible();
  await expect(page.getByTestId("example-sku")).toHaveText("SKU-00001");

  await page.getByLabel("Nombre", { exact: true }).fill("Llavero Prueba");
  await page.getByLabel("Sección", { exact: true }).selectOption("charmy");
  await page.getByLabel("Prefijo SKU").fill("lpe");
  await expect(page.getByTestId("example-sku")).toHaveText("LPE-00001");

  await page.getByRole("button", { name: "Agregar opción" }).click();
  await page.getByLabel("Código de opción 1").fill("presentation");
  await page.getByLabel("Etiqueta de opción 1").fill("Presentación");
  await expect(page.getByLabel("Permitir MIX 1")).toBeDisabled();
  await page.getByLabel("Código de valor 1.1").fill("PZA");
  await page.getByLabel("Etiqueta de valor 1.1").fill("Pieza");
  await page.getByLabel("Piezas de valor 1.1").fill("1");
  await page.getByRole("button", { name: "Agregar valor" }).click();
  await page.getByLabel("Código de valor 1.2").fill("MDC");
  await page.getByLabel("Etiqueta de valor 1.2").fill("Media docena");
  await page.getByLabel("Piezas de valor 1.2").fill("6");
  await expect(page.getByTestId("example-sku")).toHaveText("LPE-00001-PZA");

  await page.getByRole("button", { name: "Agregar opción" }).click();
  await page.getByLabel("Código de opción 2").fill("color");
  await page.getByLabel("Etiqueta de opción 2").fill("Color");
  await page.getByLabel("Código de valor 2.1").fill("GRI");
  await page.getByLabel("Etiqueta de valor 2.1").fill("Gris");
  await page.getByLabel("Permitir MIX 2").check();
  await page.getByLabel("Código de valor 2.2").fill("MIX");
  await expect(page.getByTestId("example-sku")).toHaveText(
    "LPE-00001-PZA-GRI",
  );

  await page.getByRole("button", { name: "Agregar atributo" }).click();
  await page.getByLabel("Código de atributo 1").fill("material");
  await page.getByLabel("Etiqueta de atributo 1").fill("Material");
  await page.getByLabel("Tipo de atributo 1").selectOption("choice");
  await page
    .getByLabel("Opciones de atributo 1")
    .fill("Algodón, Poliéster");
  await page.getByLabel("Obligatorio 1").check();
  await attachScreenshot(page, testInfo, "category-new-form.png");

  await page.getByRole("button", { name: "Guardar categoría" }).click();
  await expect(page).toHaveURL(/\/anime\/categories$/);
  await expect(
    page.getByRole("list", { name: "Categorías" }).getByText("Llavero Prueba"),
  ).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Categorías" }).getByText("Prefijo SKU: LPE"),
  ).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Categorías" }).getByText("Color:"),
  ).toBeVisible();
});

test("validates options and attributes before saving", async ({ page }) => {
  await signIn(page, VALID_EMAIL);
  await openCategories(page);
  await page.getByRole("link", { name: "Nueva categoría" }).click();

  const validation = page.locator("main ul[role='alert']");
  await page.getByRole("button", { name: "Guardar categoría" }).click();
  await expect(validation).toContainText(
    "Escribe el nombre de la categoría.",
  );
  await expect(validation).toContainText(
    "El prefijo SKU debe tener exactamente tres letras mayúsculas A-Z.",
  );

  await page.getByLabel("Nombre", { exact: true }).fill("Categoría Prueba");
  await page.getByLabel("Prefijo SKU").fill("CPR");
  await page.getByRole("button", { name: "Agregar opción" }).click();
  await page.getByLabel("Código de opción 1").fill("presentation");
  await page.getByLabel("Etiqueta de opción 1").fill("Presentación");
  await page.getByLabel("Código de valor 1.1").fill("PZA");
  await page.getByLabel("Etiqueta de valor 1.1").fill("Pieza");
  await page.getByLabel("Piezas de valor 1.1").fill("2");
  await page.getByRole("button", { name: "Agregar atributo" }).click();
  await page.getByLabel("Código de atributo 1").fill("material");
  await page.getByLabel("Tipo de atributo 1").selectOption("choice");

  await page.getByRole("button", { name: "Guardar categoría" }).click();
  await expect(validation).toContainText(
    "El valor PZA debe tener exactamente una pieza.",
  );
  await expect(validation).toContainText(
    "El atributo 1 necesita una etiqueta.",
  );
  await expect(validation).toContainText(
    "El atributo 1 de tipo Elección necesita opciones.",
  );
  await expect(page).toHaveURL(/\/anime\/categories\/new$/);
});

test("hides creation from a user without catalog.manage_categories", async ({
  page,
}, testInfo) => {
  await signIn(page, CATALOG_EMAIL);
  await openCategories(page);

  await expect(page.getByRole("link", { name: "Nueva categoría" })).toHaveCount(0);
  await expect(
    page.getByRole("list", { name: "Categorías" }).getByText("Frazada"),
  ).toBeVisible();
  await attachScreenshot(page, testInfo, "categories-no-create.png");

  await page.goto("/anime/categories/new");
  await expect(
    page.getByRole("heading", { name: "Sin permiso" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Guardar categoría" }),
  ).toHaveCount(0);
});
