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
  await expect(
    page.getByRole("heading", { name: "Productos", level: 2 }),
  ).toBeVisible();
}

test("publishes one product from its detail page", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await openProducts(page);

  const results = page.getByRole("list", { name: "Productos" });
  const productLink = results.getByRole("link", { name: /Frazada Otoño/ });
  await expect(productLink.getByText("Oculto en línea")).toBeVisible();
  await productLink.click();

  await expect(page).toHaveURL(/\/anime\/products\/15$/);
  await expect(
    page.getByRole("heading", { name: "Frazada Otoño" }),
  ).toBeVisible();

  const toggle = page.getByRole("switch", {
    name: "Mostrar en la tienda en línea",
  });
  await expect(toggle).toBeEnabled();
  await expect(toggle).not.toBeChecked();
  await attachScreenshot(page, testInfo, "products-publish-detail-hidden.png");

  await toggle.click();
  await expect(page.getByRole("status")).toHaveText("Producto publicado.");
  await expect(toggle).toBeChecked();
  await attachScreenshot(page, testInfo, "products-publish-detail-published.png");

  await page.getByRole("link", { name: "Volver a Productos" }).click();
  await expect(page).toHaveURL(/\/anime\/products$/);
  await expect(
    results.getByRole("link", { name: /Frazada Otoño/ }).getByText("Publicado"),
  ).toBeVisible();
});

test("unpublishes a product from its detail page", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await openProducts(page);

  const results = page.getByRole("list", { name: "Productos" });
  const productLink = results.getByRole("link", { name: /Frazada Térmica/ });
  await expect(productLink.getByText("Publicado")).toBeVisible();
  await productLink.click();

  await expect(page).toHaveURL(/\/anime\/products\/12$/);
  const toggle = page.getByRole("switch", {
    name: "Mostrar en la tienda en línea",
  });
  await expect(toggle).toBeChecked();

  await toggle.click();
  await expect(page.getByRole("status")).toHaveText(
    "Producto oculto en línea.",
  );
  await expect(toggle).not.toBeChecked();
  await attachScreenshot(page, testInfo, "products-unpublish-detail-hidden.png");

  await page.getByRole("link", { name: "Volver a Productos" }).click();
  await expect(page).toHaveURL(/\/anime\/products$/);
  await expect(
    results
      .getByRole("link", { name: /Frazada Térmica/ })
      .getByText("Oculto en línea"),
  ).toBeVisible();
});

test("clears the selection when the page changes", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await openProducts(page);

  const actions = page.getByRole("group", {
    name: "Acciones de publicación",
  });

  await page
    .getByRole("checkbox", { name: "Seleccionar Frazada Térmica" })
    .check();
  await expect(actions).toContainText("1 seleccionado");

  await page.getByLabel("Tienda").selectOption("home");
  await expect(page).toHaveURL(/\/home\/products$/);
  await expect(actions).toHaveCount(0);

  const results = page.getByRole("list", { name: "Productos" });
  await page
    .getByRole("checkbox", {
      name: "Seleccionar Artículo Hogar 1",
      exact: true,
    })
    .check();
  await expect(actions).toContainText("1 seleccionado");
  await attachScreenshot(
    page,
    testInfo,
    "products-publish-page1-selection.png",
  );

  await page.getByRole("button", { name: "Siguiente" }).click();
  await expect(page.getByText("Página 2")).toBeVisible();
  await expect(actions).toHaveCount(0);
  await expect(
    results.getByText("Artículo Hogar 20", { exact: true }),
  ).toBeVisible();
  await expect(
    results.getByText("Artículo Hogar 1", { exact: true }),
  ).toHaveCount(0);
  await attachScreenshot(page, testInfo, "products-publish-page2.png");
});

test("publishes several products and unpublishes them from the list", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await openProducts(page);

  const results = page.getByRole("list", { name: "Productos" });
  const actions = page.getByRole("group", {
    name: "Acciones de publicación",
  });

  await page
    .getByRole("checkbox", { name: "Seleccionar Frazada Térmica" })
    .check();
  await page
    .getByRole("checkbox", { name: "Seleccionar Frazada Otoño" })
    .check();
  await expect(actions).toContainText("2 seleccionados");
  await attachScreenshot(page, testInfo, "products-publish-selection.png");

  await actions.getByRole("button", { name: "Publicar" }).click();
  await expect(page.getByRole("status")).toHaveText("Productos publicados.");
  await expect(
    results.getByRole("link", { name: /Frazada Térmica/ }).getByText("Publicado"),
  ).toBeVisible();
  await expect(
    results.getByRole("link", { name: /Frazada Otoño/ }).getByText("Publicado"),
  ).toBeVisible();
  await expect(actions).toHaveCount(0);
  await attachScreenshot(page, testInfo, "products-publish-several.png");

  await page
    .getByRole("checkbox", { name: "Seleccionar Frazada Térmica" })
    .check();
  await page
    .getByRole("checkbox", { name: "Seleccionar Frazada Otoño" })
    .check();
  await actions.getByRole("button", { name: "Ocultar en línea" }).click();
  await expect(page.getByRole("status")).toHaveText(
    "Productos ocultos en línea.",
  );
  await expect(
    results
      .getByRole("link", { name: /Frazada Térmica/ })
      .getByText("Oculto en línea"),
  ).toBeVisible();
  await expect(
    results
      .getByRole("link", { name: /Frazada Otoño/ })
      .getByText("Oculto en línea"),
  ).toBeVisible();
  await attachScreenshot(page, testInfo, "products-unpublish-several.png");
});

test("rejects a publish without a cover and disables the detail toggle", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await openProducts(page);

  const results = page.getByRole("list", { name: "Productos" });
  const actions = page.getByRole("group", {
    name: "Acciones de publicación",
  });

  await page
    .getByRole("checkbox", { name: "Seleccionar Frazada Invierno" })
    .check();
  await actions.getByRole("button", { name: "Publicar" }).click();

  const alert = page.getByRole("alert").filter({
    hasText: "A product needs an approved cover",
  });
  await expect(alert).toContainText("Frazada Invierno");
  await expect(
    results
      .getByRole("link", { name: /Frazada Invierno/ })
      .getByText("Oculto en línea"),
  ).toBeVisible();
  await attachScreenshot(page, testInfo, "products-publish-no-cover-error.png");

  await results.getByRole("link", { name: /Frazada Invierno/ }).click();
  await expect(page).toHaveURL(/\/anime\/products\/13$/);

  const toggle = page.getByRole("switch", {
    name: "Mostrar en la tienda en línea",
  });
  await expect(toggle).toBeDisabled();
  await expect(
    page.getByText("Toma la foto de portada para poder publicarlo"),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Tomar foto de portada" }),
  ).toHaveAttribute("href", /\/anime\/photos\/new\?product=13$/);
  await attachScreenshot(page, testInfo, "products-publish-detail-no-cover.png");
});

test("publishes in one store without leaking into another", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await openProducts(page);

  const results = page.getByRole("list", { name: "Productos" });
  const actions = page.getByRole("group", {
    name: "Acciones de publicación",
  });

  await page
    .getByRole("checkbox", { name: "Seleccionar Frazada Térmica" })
    .check();
  await actions.getByRole("button", { name: "Publicar" }).click();
  await expect(page.getByRole("status")).toHaveText("Productos publicados.");

  const requestedStores: Array<string | null> = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/backend/api/v1/staff/products/")) {
      requestedStores.push(request.headers()["x-store"] ?? null);
    }
  });

  const homeProducts = page.waitForRequest(
    (request) =>
      request.method() === "GET" &&
      request.url().includes("/api/backend/api/v1/staff/products/") &&
      request.headers()["x-store"] === "home",
  );
  await page.getByLabel("Tienda").selectOption("home");
  await homeProducts;

  await expect(page).toHaveURL(/\/home\/products$/);
  await expect(
    results.getByRole("link", { name: /Manta Hogar/ }).getByText("Oculto en línea"),
  ).toBeVisible();
  await expect(
    results.getByRole("link", { name: /Frazada Térmica/ }),
  ).toHaveCount(0);
  await expect(
    results.getByRole("link", { name: /Frazada Otoño/ }),
  ).toHaveCount(0);
  expect(requestedStores).toContain("home");
  expect(requestedStores.every((store) => store === "anime" || store === "home")).toBe(
    true,
  );
  await attachScreenshot(page, testInfo, "products-publish-store-isolation.png");
});
