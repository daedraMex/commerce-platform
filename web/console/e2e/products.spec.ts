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

test("lists products with and without a cover, including inactive ones, and shows active variants", async ({
  page,
}, testInfo) => {
  await signIn(page);
  await openProducts(page);

  const results = page.getByRole("list", { name: "Productos" });

  await expect(
    results.getByRole("link", { name: /Frazada Térmica/ }),
  ).toBeVisible();
  await expect(
    results.getByRole("link", { name: /Frazada Invierno/ }),
  ).toBeVisible();
  await expect(
    results.getByRole("link", { name: /Frazada Retirada/ }),
  ).toBeVisible();
  await expect(results.getByText("Activo", { exact: true })).toHaveCount(4);
  await expect(results.getByText("Inactivo", { exact: true })).toHaveCount(1);
  await expect(
    page.getByAltText("Frazada térmica azul con estrellas"),
  ).toBeVisible();
  await expect(
    results
      .getByRole("link", { name: /Frazada Invierno/ })
      .getByText("Sin foto"),
  ).toBeVisible();
  await attachScreenshot(page, testInfo, "products-list.png");

  await results.getByRole("link", { name: /Frazada Térmica/ }).click();
  await expect(page).toHaveURL(/\/anime\/products\/12$/);
  await expect(
    page.getByRole("heading", { name: "Frazada Térmica" }),
  ).toBeVisible();
  await expect(page.getByText("Frazada", { exact: true })).toBeVisible();
  await expect(page.getByText("Activo", { exact: true })).toBeVisible();
  await expect(
    page.getByAltText("Frazada térmica azul con estrellas"),
  ).toBeVisible();

  const variants = page.getByRole("region", { name: "Variantes activas" });
  await expect(variants.getByText("FRZ-00001-IND")).toBeVisible();
  await expect(variants.getByText("FRZ-00001-MAT")).toBeVisible();
  await expect(variants.getByText(/399/)).toBeVisible();
  await expect(variants.getByText(/499/)).toBeVisible();
  await attachScreenshot(page, testInfo, "products-detail-with-cover.png");

  await page.getByRole("link", { name: "Volver a Productos" }).click();
  await results.getByRole("link", { name: /Frazada Invierno/ }).click();
  await expect(page).toHaveURL(/\/anime\/products\/13$/);
  await expect(
    page.getByRole("heading", { name: "Frazada Invierno" }),
  ).toBeVisible();
  await expect(page.getByText("Sin foto")).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Variantes activas" }).getByText(
      "FRZ-00002-MAT",
    ),
  ).toBeVisible();
  await attachScreenshot(page, testInfo, "products-detail-without-cover.png");

  await page.getByRole("link", { name: "Volver a Productos" }).click();
  await results.getByRole("link", { name: /Frazada Retirada/ }).click();
  await expect(page).toHaveURL(/\/anime\/products\/16$/);
  await expect(
    page.getByRole("heading", { name: "Frazada Retirada" }),
  ).toBeVisible();
  await expect(page.getByText("Inactivo", { exact: true })).toBeVisible();
  await expect(
    page.getByText("Este producto no tiene variantes activas."),
  ).toBeVisible();
  await attachScreenshot(page, testInfo, "products-detail-inactive.png");
});

test("never shows another store's products and sends the request's store", async ({
  page,
}, testInfo) => {
  await signIn(page);

  const requestedStores: Array<string | null> = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/backend/api/v1/staff/products/")) {
      requestedStores.push(request.headers()["x-store"] ?? null);
    }
  });

  await openProducts(page);

  const results = page.getByRole("list", { name: "Productos" });
  await expect(
    results.getByRole("link", { name: /Frazada Térmica/ }),
  ).toBeVisible();
  await expect(
    results.getByRole("link", { name: /Manta Hogar/ }),
  ).toHaveCount(0);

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
    results.getByRole("link", { name: /Manta Hogar/ }),
  ).toBeVisible();
  await expect(
    results.getByRole("link", { name: /Frazada Térmica/ }),
  ).toHaveCount(0);
  await expect(
    results.getByRole("link", { name: /Frazada Retirada/ }),
  ).toHaveCount(0);
  await attachScreenshot(page, testInfo, "products-store-switch.png");

  expect(requestedStores).toContain("anime");
  expect(requestedStores).toContain("home");
  expect(requestedStores.every((store) => store === "anime" || store === "home")).toBe(
    true,
  );
  expect(requestedStores.at(-1)).toBe("home");
});
