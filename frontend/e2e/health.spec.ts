import { expect, test } from "@playwright/test";

test("l'application affiche l'état de l'API", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Garden Builder");
  await expect(page.getByRole("status")).toContainText("API connectée");
});

test("une API indisponible est signalée", async ({ page }) => {
  await page.route("**/api/health", (route) => route.fulfill({ status: 503 }));
  await page.goto("/");

  await expect(page.getByRole("status")).toContainText("API indisponible");
});
