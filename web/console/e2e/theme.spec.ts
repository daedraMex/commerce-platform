import { expect, test } from "@playwright/test";

import { VALID_EMAIL, VALID_PASSWORD } from "../src/mocks/handlers";

const VIEWPORTS = [
  { name: "phone", width: 390, height: 844 },
  { name: "desktop", width: 1440, height: 1024 },
] as const;

const STORES = ["chirgo", "ficticia"] as const;
const CHIRGO_BRAND = "#8999c6";
const CHIRGO_BRAND_RGB = "rgb(137, 153, 198)";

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

async function expectThemeApplied(page: import("@playwright/test").Page) {
  const result = await page.evaluate(() => ({
    fontFamily: getComputedStyle(document.body).fontFamily,
    noHorizontalScroll:
      document.documentElement.scrollWidth <= window.innerWidth,
  }));

  expect(result.fontFamily).toContain("Nunito");
  expect(result.noHorizontalScroll).toBe(true);
}

async function expectPrimaryBackground(
  locator: import("@playwright/test").Locator,
) {
  const background = await locator.evaluate(
    (element) => getComputedStyle(element).backgroundColor,
  );
  expect(background).toBe(CHIRGO_BRAND_RGB);
}

for (const store of STORES) {
  test(`applies the console theme for ${store} at phone and desktop`, async ({
    page,
  }, testInfo) => {
    const errors: string[] = [];
    page.on("console", (message) => {
      if (message.type() !== "error") {
        return;
      }
      if (message.location().url.includes("media.example.test")) {
        return;
      }
      errors.push(message.text());
    });
    page.on("pageerror", (error) => errors.push(error.message));

    await page.goto(`/sign-in?next=%2F${store}`);
    await expect(
      page.getByRole("heading", { name: "Iniciar sesión" }),
    ).toBeVisible();
    await expectPrimaryBackground(page.getByRole("button", { name: "Entrar" }));

    for (const viewport of VIEWPORTS) {
      await page.setViewportSize(viewport);
      await expectThemeApplied(page);
      await attachScreenshot(
        page,
        testInfo,
        `sign-in-${store}-${viewport.name}.png`,
      );
    }

    await page.setViewportSize(VIEWPORTS[0]);
    await page.getByLabel("Correo electrónico").fill(VALID_EMAIL);
    await page.getByLabel("Contraseña").fill(VALID_PASSWORD);
    await page.getByRole("button", { name: "Entrar" }).click();
    await expect(page).toHaveURL(new RegExp(`/${store}$`));

    const brand = await page
      .locator("[data-console-shell]")
      .evaluate((element) =>
        getComputedStyle(element).getPropertyValue("--brand").trim(),
      );
    expect(brand).toBe(CHIRGO_BRAND);

    await page.getByRole("link", { name: "Productos" }).click();
    await expect(
      page.getByRole("heading", { name: "Productos", level: 2 }),
    ).toBeVisible();
    await expectPrimaryBackground(
      page.getByRole("link", { name: "Nuevo producto" }),
    );
    for (const viewport of VIEWPORTS) {
      await page.setViewportSize(viewport);
      await expectThemeApplied(page);
      await attachScreenshot(
        page,
        testInfo,
        `products-${store}-${viewport.name}.png`,
      );
    }

    await page.setViewportSize(VIEWPORTS[0]);
    await page.getByRole("link", { name: "Categorías" }).click();
    await expect(
      page.getByRole("heading", { name: "Categorías", level: 2 }),
    ).toBeVisible();
    for (const viewport of VIEWPORTS) {
      await page.setViewportSize(viewport);
      await expectThemeApplied(page);
      await attachScreenshot(
        page,
        testInfo,
        `categories-${store}-${viewport.name}.png`,
      );
    }

    await page.getByLabel("Tema").selectOption("dark");
    await expect(page.locator("html")).toHaveClass(/dark/);
    const darkBrand = await page
      .locator("[data-console-shell]")
      .evaluate((element) =>
        getComputedStyle(element).getPropertyValue("--brand").trim(),
      );
    expect(darkBrand).toBe(CHIRGO_BRAND);

    const aliases = await page.evaluate(() => {
      const wrapper = document.querySelector<HTMLElement>("[data-brand-store]");
      const primaryElement = document.querySelector<HTMLElement>(
        "[data-console-shell] .bg-primary",
      );
      if (!wrapper || !primaryElement) {
        return null;
      }
      wrapper.style.setProperty("--brand", "#ff0000");
      wrapper.style.setProperty("--brand-foreground", "#ffffff");
      const style = getComputedStyle(wrapper);
      return {
        primary: style.getPropertyValue("--primary").trim(),
        primaryForeground: style.getPropertyValue("--primary-foreground").trim(),
        ring: style.getPropertyValue("--ring").trim(),
        primaryBackground: getComputedStyle(primaryElement).backgroundColor,
      };
    });
    expect(aliases).toEqual({
      primary: "#ff0000",
      primaryForeground: "#ffffff",
      ring: "#ff0000",
      primaryBackground: "rgb(255, 0, 0)",
    });

    expect(errors).toEqual([]);
  });
}
