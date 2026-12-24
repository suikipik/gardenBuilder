import { expect, test } from "@playwright/test";
import { clickPhoto, createGarden, drawParcel, photoPosition, save } from "./helpers";

test("mare, ruisseau et boisement s'ajoutent au plan", async ({ page }) => {
  await createGarden(page, "Zone humide");
  await drawParcel(page);
  await page.getByRole("button", { name: "+ Mare" }).click();
  await clickPhoto(page, [[480, 300], [640, 300], [640, 460], [480, 460]]);
  await page.getByRole("button", { name: "+ Ruisseau" }).click();
  await clickPhoto(page, [[80, 200], [400, 200]]);
  await page.getByLabel("Largeur du ruisseau (m)").fill("0.8");
  // Une zone peut dépasser de la parcelle, et son type se corrige après coup.
  await page.getByRole("button", { name: "+ Massif" }).click();
  await clickPhoto(page, [[5, 100], [60, 100], [60, 500]]);
  await page.getByLabel("Type de la zone").selectOption("Boisement");
  await save(page).click();
  await expect(page.getByRole("status")).toHaveText("Plan enregistré");
  await page.reload();

  const legend = page.locator(".legend li").filter({ visible: true });
  await expect(legend.filter({ hasText: /^A\. Mare : (3,9|4,0|4,1) m²$/ })).toBeVisible();
  await expect(legend.filter({ hasText: /^C\. Ruisseau : (3,9|4,0|4,1) m de long$/ })).toBeVisible();
  await expect(legend.filter({ hasText: /^B\. Boisement : / })).toBeVisible();
  await page.getByRole("button", { name: "C. Ruisseau", exact: true }).click();
  await expect(page.getByLabel("Largeur du ruisseau (m)")).toHaveValue("0.8");
});

test("trois plantes sont placées, modifiées et retrouvées", async ({ page }) => {
  await createGarden(page, "Jardin planté");
  await drawParcel(page);
  await save(page).click();
  await page.getByRole("link", { name: "2. Plantes" }).click();
  const status = page.getByRole("status").filter({ visible: true });

  const species = page.getByLabel("Espèce à placer");
  await species.selectOption("Bouleau verruqueux");
  await page.getByRole("button", { name: "Placer sur la photo" }).click();
  await clickPhoto(page, [[240, 220]]);
  await species.selectOption("Genêt à balais");
  await clickPhoto(page, [[560, 220]]);
  await species.selectOption("Jonc diffus");
  await clickPhoto(page, [[560, 420], [300, 420]]);
  await expect(page.getByRole("heading", { name: "Inventaire (4)" })).toBeVisible();

  await page.getByRole("button", { name: "Supprimer cette plante" }).click();
  await page.getByRole("button", { name: "Bouleau verruqueux 1" }).click();
  await page.getByLabel("Nom", { exact: true }).fill("Bouleau de la mare");
  await page.getByLabel("Hauteur (m)").fill("7.5");
  await page.getByLabel("Diamètre de la couronne (m)").fill("0");
  const savePlants = page.getByRole("button", { name: "Enregistrer les plantes" });
  await expect(savePlants).toBeDisabled();
  await page.getByLabel("Diamètre de la couronne (m)").fill("2");

  // Glisser la croix déplace la plante de 1 m vers la droite.
  const from = await photoPosition(page, 240, 220);
  const to = await photoPosition(page, 320, 220);
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(to.x, to.y, { steps: 4 });
  await page.mouse.up();

  // Changer d'étape ne perd pas la saisie en cours.
  await page.getByRole("link", { name: "1. Plan" }).click();
  await page.getByRole("link", { name: "2. Plantes" }).click();
  await savePlants.click();
  await expect(status).toHaveText("Plantes enregistrées");

  const id = /projects\/([\w-]+)/.exec(page.url())![1];
  const { inventory } = await (await page.request.get(`/api/projects/${id}`)).json();
  expect(inventory.plants).toHaveLength(3);
  const [birch] = inventory.plants;
  expect(birch).toMatchObject({ name: "Bouleau de la mare", height_m: 7.5, crown_diameter_m: 2 });
  expect(Math.abs(birch.position_m[0] - 3)).toBeLessThan(0.05);
  expect(Math.abs(birch.position_m[1] - 4)).toBeLessThan(0.05);

  await page.reload();
  await expect(page.getByRole("heading", { name: "Inventaire (3)" })).toBeVisible();
  await expect(page.locator(".plan .crown").filter({ visible: true })).toHaveCount(3);
  // Même numéro dans la liste, sur la photo et sur le plan ; cliquer le plan sélectionne.
  const row = page.locator(".inventory li").filter({ hasText: "Bouleau de la mare" });
  await expect(row.locator(".badge")).toHaveText("1");
  await expect(page.locator(".handle .map-label").filter({ visible: true })).toHaveText(["1", "2", "3"]);
  const onPlan = page.locator(".plan .plant").filter({ visible: true });
  await expect(onPlan.locator(".map-label")).toHaveText(["1", "2", "3"]);
  await row.hover();
  await expect(onPlan.first().locator(".crown")).toHaveClass(/selected/);
  await expect(onPlan.nth(1).locator(".crown")).not.toHaveClass(/selected/);
  await onPlan.first().locator(".crown").click();
  await expect(page.getByRole("heading", { name: "Plante n° 1" })).toBeVisible();
  await expect(page.getByLabel("Hauteur (m)")).toHaveValue("7.5");
  await page.screenshot({ path: test.info().outputPath("plants.png"), fullPage: true });
});
