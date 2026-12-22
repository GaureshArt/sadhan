import { test, expect } from "@playwright/test";

test("theme follows the system until changed and persists across pages", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  const body = page.locator("body");
  const light = page.getByRole("button", { name: "Switch to light mode" });
  const dark = page.getByRole("button", { name: "Switch to dark mode" });
  await expect(body).toHaveCSS("background-color", "rgb(21, 19, 44)");
  await light.click();
  await page.goto("/docs/");
  await expect(body).toHaveCSS("background-color", "rgb(247, 247, 255)");
  await dark.click();
  await page.emulateMedia({ colorScheme: "light" });
  await page.reload();
  await expect(light).toBeVisible();
  await expect(body).toHaveCSS("background-color", "rgb(21, 19, 44)");
});
