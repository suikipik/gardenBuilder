import { expect, test } from "@playwright/test";
import { clickPhoto, createGarden, drawParcel, save } from "./helpers";

test("le jardin évolue sur trois horizons", async ({ page }) => {
  await createGarden(page, "Jardin qui pousse");
  await drawParcel(page);
  await save(page).click();
  await page.getByRole("link", { name: "3. Évolution" }).click();
  const run = page.getByRole("button", { name: "Lancer la simulation" });
  await expect(run).toBeDisabled();
  await expect(page.getByText("Placez puis enregistrez au moins une plante")).toBeVisible();

  // Deux genêts de 1,5 m de couronne, à 1,8 m l'un de l'autre : ils finissent par se toucher.
  await page.getByRole("link", { name: "2. Plantes" }).click();
  await page.getByLabel("Espèce à placer").selectOption("Genêt à balais");
  await page.getByRole("button", { name: "Placer sur la photo" }).click();
  await clickPhoto(page, [[300, 300], [444, 300]]);
  await page.getByRole("button", { name: "Enregistrer les plantes" }).click();
  const status = page.getByRole("status").filter({ visible: true });
  await expect(status).toHaveText("Plantes enregistrées");

  await page.getByRole("link", { name: "3. Évolution" }).click();
  await run.click();
  await expect(status).toHaveText("Simulation à jour");
  const horizon = page.getByRole("group", { name: "Horizon" });
  await expect(horizon.getByRole("button")).toHaveText(["Aujourd'hui", "T+1", "T+5", "T+10"]);
  const plan = page.locator(".plan").filter({ visible: true });
  await expect(plan.locator(".shadows line")).toHaveCount(2);

  const overlaps = page.getByRole("row", { name: /Couronnes qui se recouvrent/ });
  await expect(overlaps.getByRole("cell")).toHaveText(["0", "0", "1", "1"]);
  const alerts = page.locator(".alerts li");
  await horizon.getByRole("button", { name: "Aujourd'hui" }).click();
  await expect(alerts).toHaveText([/^Info : .* il reste 0,3 m entre les couronnes\.$/]);
  const frame = await plan.locator("svg").getAttribute("viewBox");
  const crown = plan.locator(".crown").first();
  const before = Number(await crown.getAttribute("r"));
  await horizon.getByRole("button", { name: "T+10" }).click();
  await expect(alerts).toHaveText([
    /^Attention : 1\. Genêt à balais 1 et 2\. Genêt à balais 2 : les couronnes se recouvrent/,
  ]);
  expect(Number(await crown.getAttribute("r"))).toBeGreaterThan(before);
  // Même cadre à chaque horizon : les tailles restent comparables à l'œil.
  expect(await plan.locator("svg").getAttribute("viewBox")).toBe(frame);

  // Un soleil d'hiver allonge les ombres.
  const shade = page.getByRole("row", { name: /Ombre indicative/ }).getByRole("cell").first();
  const shadeInSpring = await shade.textContent();
  await page.getByLabel("Soleil").selectOption("Midi, hiver");
  await expect(status).toHaveText("Soleil modifié : relancez la simulation.");
  await run.click();
  await expect(shade).not.toHaveText(shadeInSpring!);

  // La simulation est retrouvée, puis signalée comme périmée quand le jardin change.
  await page.reload();
  await expect(status).toHaveText("Simulation à jour");
  await expect(page.getByLabel("Soleil").locator("option:checked")).toHaveText("Midi, hiver");
  await page.screenshot({ path: test.info().outputPath("simulation.png"), fullPage: true });
  await page.getByRole("link", { name: "2. Plantes" }).click();
  await page.getByRole("button", { name: "Genêt à balais 2" }).click();
  await page.getByRole("button", { name: "Supprimer cette plante" }).click();
  await page.getByRole("button", { name: "Enregistrer les plantes" }).click();
  await expect(status).toHaveText("Plantes enregistrées");
  await page.getByRole("link", { name: "3. Évolution" }).click();
  await expect(status).toContainText("relancez la simulation");
  await expect(plan.locator(".crown")).toHaveCount(2);
  await run.click();
  await expect(plan.locator(".crown")).toHaveCount(1);
});
