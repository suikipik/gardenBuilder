import { expect, test } from "@playwright/test";
import { createGarden, drawParcel, save } from "./helpers";

test("le jardin pousse d'aujourd'hui à T+10", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    if (/THREE|WebGL.*error|shader/i.test(message.text())) problems.push(message.text());
  });
  await createGarden(page, "Jardin qui pousse");
  await drawParcel(page);
  await save(page).click();
  await expect(page.getByRole("link", { name: "2. Plantes" })).toBeVisible();
  const id = /projects\/([\w-]+)/.exec(page.url())![1];
  const plant = (plantId: string, species: string, x: number) => ({
    id: plantId,
    species_id: species,
    name: plantId,
    position_m: [x, 3],
    height_m: 1.2,
    crown_diameter_m: 1,
    confidence: 1,
  });
  const plants = [plant("Bouleau", "betula-pendula", 2), plant("Chêne", "quercus-robur", 6)];
  await page.request.put(`/api/projects/${id}/inventory`, { data: { plants } });
  await page.request.post(`/api/projects/${id}/simulations`, { data: {} });

  await page.goto(`/#/projects/${id}/renders`);
  await page.getByLabel("Horizon").selectOption("Croissance animée, sur 10 ans");
  await page.getByRole("button", { name: "Générer la scène 3D" }).click();
  await expect(
    page.getByRole("heading", { name: "Jardin actuel, croissance sur 10 ans" }),
  ).toBeVisible();
  await expect(page.getByRole("status").filter({ visible: true })).toHaveText(
    "Scène chargée : 2 plantes",
  );

  const canvas = page.locator(".scene canvas");
  const slider = page.getByRole("slider", { name: "Année" });
  const moment = page.locator(".player .moment");
  // Pas de lecture automatique.
  await expect(moment).toHaveText("Aujourd'hui");
  const today = await canvas.screenshot();
  await page.screenshot({ path: test.info().outputPath("aujourdhui.png"), fullPage: true });

  await slider.fill("10");
  await expect(moment).toHaveText("Dans 10 ans");
  const last = await canvas.screenshot();
  expect(last.equals(today)).toBe(false);
  await page.screenshot({ path: test.info().outputPath("t10.png"), fullPage: true });
  // Revenir en arrière redonne exactement la même image.
  await slider.fill("0");
  expect((await canvas.screenshot()).equals(today)).toBe(true);

  // La lecture avance seule, s'arrête sur demande, puis à la fin.
  await page.getByRole("button", { name: "Lecture" }).click();
  await expect.poll(async () => Number(await slider.inputValue())).toBeGreaterThan(0.1);
  await page.getByRole("button", { name: "Pause" }).click();
  const paused = await slider.inputValue();
  expect(Number(paused)).toBeLessThan(5);
  await page.waitForTimeout(300);
  expect(await slider.inputValue()).toBe(paused);
  await slider.fill("9.9");
  await page.getByRole("button", { name: "Lecture" }).click();
  await expect(moment).toHaveText("Dans 10 ans", { timeout: 15_000 });
  await expect(page.getByRole("button", { name: "Lecture" })).toBeVisible();
  expect(problems).toEqual([]);
});
