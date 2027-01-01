import { expect, test } from "@playwright/test";

test("opens Chirgo Store on a phone viewport", async ({ page }) => {
  await page.goto("/");

  await expect(
    page.getByRole("heading", { name: "Chirgo Store" }),
  ).toBeVisible();
});
