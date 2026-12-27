import { expect, type Page, test } from "@playwright/test";
import { clickPhoto, createGarden, drawParcel, save } from "./helpers";

/** Ajoute un chêne au jardin ouvert et le simule, directement par l'API. */
async function simulateOak(page: Page) {
  await expect(page.getByRole("link", { name: "2. Plantes" })).toBeVisible();
  const id = /projects\/([\w-]+)/.exec(page.url())![1];
  const api = `/api/projects/${id}`;
  const plant = {
    id: "p1",
    species_id: "quercus-robur",
    name: "Chêne",
    position_m: [4, 3],
    height_m: 3,
    crown_diameter_m: 2,
    confidence: 1,
  };
  await page.request.put(`${api}/inventory`, { data: { plants: [plant] } });
  const simulation = await (await page.request.post(`${api}/simulations`, { data: {} })).json();
  return { api, simulation };
}

test("un état simulé devient une scène 3D", async ({ page }) => {
  // Une texture illisible ou un shader invalide ne se signale que dans la console.
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    if (/THREE|WebGL.*error|shader/i.test(message.text())) problems.push(message.text());
  });
  await createGarden(page, "Jardin en 3D");
  await drawParcel(page);
  await save(page).click();
  await page.getByRole("link", { name: "5. 3D" }).click();
  await expect(page.getByText("Lancez d'abord une simulation")).toBeVisible();

  await page.getByRole("link", { name: "2. Plantes" }).click();
  const species = page.getByLabel("Espèce à placer");
  await species.selectOption("Bouleau verruqueux");
  await page.getByRole("button", { name: "Placer sur la photo" }).click();
  await clickPhoto(page, [[240, 220]]);
  await species.selectOption("Jonc diffus");
  await clickPhoto(page, [[560, 420]]);
  await page.getByRole("button", { name: "Enregistrer les plantes" }).click();
  const status = page.getByRole("status").filter({ visible: true });
  await expect(status).toHaveText("Plantes enregistrées");
  await page.getByRole("link", { name: "3. Évolution" }).click();
  await page.getByRole("button", { name: "Lancer la simulation" }).click();
  await expect(status).toHaveText("Simulation à jour");
  await page.getByRole("link", { name: "4. Scénarios" }).click();
  await page.getByLabel("Espèce candidate").selectOption("Noisetier");
  await page.getByLabel("Nom du scénario").fill("Avec un noisetier");
  await clickPhoto(page, [[440, 300]]);
  await page.getByRole("button", { name: "Calculer le scénario" }).click();
  await expect(status).toHaveText("Scénario à jour");

  await page.getByRole("link", { name: "5. 3D" }).click();
  const generate = page.getByRole("button", { name: "Générer la scène 3D" });
  await generate.click();
  await expect(status).toHaveText("Scène chargée : 2 plantes");
  await expect(page.getByRole("heading", { name: "Jardin actuel, T+5" })).toBeVisible();

  // Variante et horizon demandés.
  await page.getByLabel("Futur à représenter").selectOption("Scénario : Avec un noisetier");
  await page.getByLabel("Horizon").selectOption("T+10");
  await generate.click();
  await expect(page.getByRole("heading", { name: "Avec un noisetier, T+10" })).toBeVisible();
  await expect(status).toHaveText("Scène chargée : 3 plantes");

  // La scène est réellement dessinée, et la vue de dessus la change.
  const canvas = page.locator(".scene canvas");
  const oblique = await canvas.screenshot();
  await page.screenshot({ path: test.info().outputPath("scene.png"), fullPage: true });
  await page.getByRole("button", { name: "Vue de dessus" }).click();
  expect((await canvas.screenshot()).equals(oblique)).toBe(false);
  await page.screenshot({ path: test.info().outputPath("dessus.png"), fullPage: true });

  // Le bouleau texturé se regarde de près.
  const above = await canvas.screenshot();
  await page.getByLabel("Voir de près").selectOption("1. Bouleau verruqueux 1");
  expect((await canvas.screenshot()).equals(above)).toBe(false);
  await page.screenshot({ path: test.info().outputPath("bouleau.png"), fullPage: true });
  expect(problems).toEqual([]);

  // Les rendus sont retrouvés après rechargement.
  await page.reload();
  await expect(status).toHaveText("Scène chargée : 3 plantes");
  await expect(page.locator(".renders li")).toHaveCount(2);
  await page.getByRole("button", { name: "Jardin actuel, T+5" }).click();
  await expect(status).toHaveText("Scène chargée : 2 plantes");
});

test("attente, erreur et relance d'un rendu sont visibles", async ({ page }) => {
  await createGarden(page, "Rendu en panne");
  await drawParcel(page);
  await save(page).click();
  const { api, simulation } = await simulateOak(page);
  const queued = await (
    await page.request.post(`${api}/renders`, {
      data: { source_simulation_id: simulation.simulation_id, horizon_years: 1 },
    })
  ).json();

  // Le vrai worker est trop rapide et ne tombe pas en panne : on simule ses réponses.
  let answer: object = { ...queued, status: "queued", manifest: null };
  await page.route(`**${api}/renders`, (route) => route.fulfill({ json: [answer] }));
  await page.goto(`/#/projects/${simulation.project_id}/renders`);
  await expect(page.getByRole("status")).toHaveText(/^En attente/);
  answer = { ...queued, status: "running", manifest: null };
  await expect(page.getByRole("status")).toHaveText(/^En cours/);
  answer = {
    ...queued,
    status: "failed",
    manifest: {
      artifacts: [],
      error: { code: "STORAGE_FAILED", message: "Écriture de la scène impossible : disque plein" },
      generator_version: "0.1.0",
      asset_catalog_version: "0.1.0",
    },
  };
  await expect(page.getByRole("alert")).toHaveText(/disque plein \(code STORAGE_FAILED\)/);

  await page.unroute(`**${api}/renders`);
  await page.route(`**${api}/renders/*/retry`, (route) =>
    route.fulfill({ status: 202, json: { ...queued, render_id: "retried", status: "queued" } }),
  );
  await page.getByRole("button", { name: "Relancer ce rendu" }).click();
  await expect(page.locator(".renders li").filter({ hasText: "Terminé" })).toBeVisible();
});

test("une scène illisible est signalée", async ({ page }) => {
  await createGarden(page, "Scène perdue");
  await drawParcel(page);
  await save(page).click();
  const { api, simulation } = await simulateOak(page);
  await page.request.post(`${api}/renders`, {
    data: { source_simulation_id: simulation.simulation_id, horizon_years: 1 },
  });
  await page.route("**/scene", (route) => route.fulfill({ status: 404, body: "" }));
  await page.goto(`/#/projects/${simulation.project_id}/renders`);
  await expect(page.getByRole("alert")).toHaveText(/n'a pas pu être chargée.*HTTP 404/);
});
