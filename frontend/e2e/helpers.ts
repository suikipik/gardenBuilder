import { fileURLToPath } from "node:url";
import { expect, type Page } from "@playwright/test";

// Vue du dessus de 800 × 600 px, 80 px par mètre : parcelle de 8 × 6 m.
export const PHOTO = fileURLToPath(new URL("./fixtures/jardin.png", import.meta.url));

export async function photoPosition(page: Page, x: number, y: number) {
  const canvas = page.getByTestId("photo-canvas").filter({ visible: true });
  await page.getByTestId("photo-viewport").filter({ visible: true }).scrollIntoViewIfNeeded();
  const box = (await canvas.boundingBox())!;
  return { x: box.x + (x / 800) * box.width, y: box.y + (y / 600) * box.height };
}

export async function clickPhoto(page: Page, points: [number, number][]) {
  for (const point of points) {
    const { x, y } = await photoPosition(page, ...point);
    await page.mouse.click(x, y);
  }
}

export async function createGarden(page: Page, name: string) {
  await page.goto("/");
  await page.getByLabel("Nom du jardin").fill(name);
  await page.getByRole("button", { name: "Créer le jardin" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
}

export const save = (page: Page) => page.getByRole("button", { name: "Enregistrer le plan" });

/** Parcelle de 8 × 6 m, échelle réglée, sans l'enregistrer. */
export async function drawParcel(page: Page) {
  await page.getByLabel("Importer une photo du jardin").setInputFiles(PHOTO);
  await clickPhoto(page, [[80, 540], [720, 540], [720, 60], [80, 60]]);
  await page.getByRole("button", { name: "Échelle", exact: true }).click();
  await clickPhoto(page, [[80, 540], [720, 540]]);
  await page.getByLabel("Distance de l'échelle (m)").fill("8");
}
