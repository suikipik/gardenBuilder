import { expect, test } from "@playwright/test";
import { clickPhoto, createGarden, drawParcel, save } from "./helpers";

test("une plante candidate est comparée sans toucher à la référence", async ({ page }) => {
  await createGarden(page, "Deux futurs");
  await drawParcel(page);
  await save(page).click();
  await page.getByRole("link", { name: "4. Scénarios" }).click();
  await expect(page.getByText("pour avoir un jardin de référence")).toBeVisible();

  await page.getByRole("link", { name: "2. Plantes" }).click();
  await page.getByLabel("Espèce à placer").selectOption("Genêt à balais");
  await page.getByRole("button", { name: "Placer sur la photo" }).click();
  await clickPhoto(page, [[300, 300]]);
  await page.getByRole("button", { name: "Enregistrer les plantes" }).click();
  const status = page.getByRole("status").filter({ visible: true });
  await expect(status).toHaveText("Plantes enregistrées");
  const id = /projects\/([\w-]+)/.exec(page.url())![1];
  const project = await (await page.request.get(`/api/projects/${id}`)).json();

  // Un noisetier à 1,8 m du genêt.
  await page.getByRole("link", { name: "4. Scénarios" }).click();
  const run = page.getByRole("button", { name: "Calculer le scénario" });
  await expect(run).toBeDisabled();
  await page.getByLabel("Espèce candidate").selectOption("Noisetier");
  await expect(page.getByLabel("Hauteur à la plantation (m)")).toHaveValue("1.5");
  await page.getByLabel("Nom du scénario").fill("Noisetier près du genêt");
  await clickPhoto(page, [[444, 300]]);

  // Changer d'étape ne perd pas la saisie en cours.
  await page.getByRole("link", { name: "1. Plan" }).click();
  await page.getByRole("link", { name: "4. Scénarios" }).click();
  await run.click();
  await expect(status).toHaveText("Scénario à jour");

  const reference = page.getByRole("region", { name: "Référence" });
  const variant = page.getByRole("region", { name: "Variante" });
  await expect(reference.locator(".crown")).toHaveCount(1);
  await expect(variant.locator(".crown")).toHaveCount(2);
  const viewBox = await reference.locator("svg").getAttribute("viewBox");
  expect(await variant.locator("svg").getAttribute("viewBox")).toBe(viewBox);
  const overlaps = page.getByRole("row", { name: /Couronnes qui se recouvrent/ });
  await expect(overlaps.getByRole("cell")).toHaveText(["0", "1", "+1"]);
  await expect(page.getByRole("row", { name: /Surface couverte/ }).getByRole("cell").last()).toHaveText(/^\+/);
  await expect(page.locator(".alerts li")).toHaveText([
    /^Attention : 1\. Genêt à balais 1 et 2\. Candidate : Noisetier : les couronnes se recouvrent/,
  ]);
  await page.screenshot({ path: test.info().outputPath("scenario.png"), fullPage: true });
  expect(await (await page.request.get(`/api/projects/${id}`)).json()).toEqual(project);

  // Second scénario, plus loin : le premier est conservé.
  await page.getByRole("button", { name: "+ Nouveau scénario" }).click();
  await page.getByLabel("Espèce candidate").selectOption("Noisetier");
  await clickPhoto(page, [[580, 300]]);
  await run.click();
  await expect(status).toHaveText("Scénario à jour");
  await expect(overlaps.getByRole("cell").last()).toHaveText("=");
  await expect(page.getByText("La candidate n'ajoute aucune alerte")).toBeVisible();

  // Le jardin change : le scénario retrouvé est périmé, puis relancé.
  await page.reload();
  await page.getByRole("link", { name: "2. Plantes" }).click();
  await page.getByRole("button", { name: "Genêt à balais 1" }).click();
  await page.getByLabel("Diamètre de la couronne (m)").fill("0.2");
  await page.getByRole("button", { name: "Enregistrer les plantes" }).click();
  await expect(status).toHaveText("Plantes enregistrées");
  await page.getByRole("link", { name: "4. Scénarios" }).click();
  await page.getByRole("button", { name: "Noisetier près du genêt" }).click();
  await expect(status).toContainText("relancez le scénario");
  await page.getByRole("button", { name: "Relancer le scénario" }).click();
  await expect(status).toHaveText("Scénario à jour");
  await expect(page.getByRole("group", { name: "Scénarios" }).getByRole("button")).toHaveCount(3);
});
