import { devices, expect, test } from "@playwright/test";
import { createGarden, PHOTO } from "./helpers";

const { defaultBrowserType: _, ...phone } = devices["Pixel 7"];
test.use({
  ...phone,
  permissions: ["geolocation", "microphone", "clipboard-read", "clipboard-write"],
  geolocation: { latitude: 46.5, longitude: 3, accuracy: 4 },
  launchOptions: {
    args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
  },
});

test("un relevé fait sans réseau survit à une fermeture puis part au retour du réseau", async ({
  page,
  context,
}) => {
  await createGarden(page, "Jardin des mares");
  await page.getByRole("link", { name: "Relevé sur place" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Relevé : Jardin des mares");
  await expect(page.getByText("Position à ± 4 m")).toBeVisible();
  await expect(page.getByText("Reçus par le Mac : 0")).toBeVisible();
  // L'interface doit être gardée dans le téléphone avant la coupure.
  await page.waitForFunction(async () => Boolean(await caches.match("/")));
  await page.waitForFunction(() => navigator.serviceWorker.controller !== null);

  await context.setOffline(true);
  await page.getByLabel("Photo", { exact: true }).setInputFiles(PHOTO);
  await expect(page.getByAltText("Photo 1 du relevé en cours")).toBeVisible();
  await page.getByRole("button", { name: "Mémo vocal" }).click();
  await page.waitForTimeout(1200);
  await page.getByRole("button", { name: "Arrêter le mémo" }).click();
  await expect(page.getByRole("button", { name: "Refaire le mémo" })).toBeVisible();
  await page.getByLabel("Note").fill("Saule au bord de la mare");

  // Appli relancée sans réseau, par l'adresse de l'icône : le brouillon est toujours là.
  await page.goto("about:blank");
  await page.goto("/#/survey");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Relevé : Jardin des mares");
  await expect(page.getByAltText("Photo 1 du relevé en cours")).toBeVisible();
  await expect(page.getByLabel("Note")).toHaveValue("Saule au bord de la mare");
  await expect(page.getByText("Position à ± 4 m")).toBeVisible();
  await page.getByRole("button", { name: "Enregistrer le relevé" }).click();
  await expect(page.getByRole("heading", { name: "En attente : 1" })).toBeVisible();
  await expect(page.getByLabel("Note")).toHaveValue("");

  await context.setOffline(false);
  const received = page.getByRole("region", { name: "Relevés reçus" });
  await expect(received.getByText("Saule au bord de la mare")).toBeVisible();
  await expect(received.getByText("± 4 m")).toBeVisible();
  await expect(received.getByText(/Transcription/)).toBeVisible();
  await expect(page.getByRole("region", { name: "En attente d'envoi" })).toHaveCount(0);
  const photo = received.getByAltText("Photo 1");
  await photo.scrollIntoViewIfNeeded();
  await expect
    .poll(() => photo.evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBe(800);

  await page.getByRole("button", { name: "Copier la demande" }).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain("Jardin des mares");

  // Rien ne dépasse de l'écran du téléphone.
  const overflow = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(await overflow()).toBeLessThanOrEqual(0);
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT, fullPage: true });

  await received.getByText("Supprimer…").click();
  await received.getByRole("button", { name: "Supprimer définitivement" }).click();
  await expect(page.getByText("Reçus par le Mac : 0")).toBeVisible();
});
