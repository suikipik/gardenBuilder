import { expect, type Page, test } from "@playwright/test";
import { clickPhoto, createGarden, drawParcel, save } from "./helpers";

const status = (page: Page) => page.getByRole("status").filter({ visible: true });

test("de la photo à la 3D, puis fermeture, réouverture et relance", async ({ page, browser }) => {
  // Photo, plan, plantes.
  await createGarden(page, "Parcours complet");
  await drawParcel(page);
  await save(page).click();
  await page.getByRole("link", { name: "2. Plantes" }).click();
  await page.getByLabel("Espèce à placer").selectOption("Bouleau verruqueux");
  await page.getByRole("button", { name: "Placer sur la photo" }).click();
  await clickPhoto(page, [[240, 220]]);
  await page.getByRole("button", { name: "Enregistrer les plantes" }).click();
  await expect(status(page)).toHaveText("Plantes enregistrées");

  // Simulation, scénario, 3D.
  await page.getByRole("link", { name: "Synthèse" }).click();
  await expect(page.getByRole("button", { name: "Tout recalculer" })).toBeDisabled();
  await page.getByRole("link", { name: "Lancer la première" }).click();
  await page.getByRole("button", { name: "Lancer la simulation" }).click();
  await expect(status(page)).toHaveText("Simulation à jour");
  await page.getByRole("link", { name: "4. Scénarios" }).click();
  await page.getByLabel("Espèce candidate").selectOption("Noisetier");
  await page.getByLabel("Nom du scénario").fill("Avec un noisetier");
  await clickPhoto(page, [[440, 300]]);
  await page.getByRole("button", { name: "Calculer le scénario" }).click();
  await expect(status(page)).toHaveText("Scénario à jour");
  await page.getByRole("link", { name: "5. 3D" }).click();
  const generate = page.getByRole("button", { name: "Générer la scène 3D" });
  await generate.click();
  await expect(status(page)).toHaveText("Scène chargée : 1 plante");
  await page.getByLabel("Futur à représenter").selectOption("Scénario : Avec un noisetier");
  await page.getByLabel("Horizon").selectOption("T+10");
  await generate.click();
  await expect(status(page)).toHaveText("Scène chargée : 2 plantes");
  await page.close();

  // Nouveau navigateur, sans rien de l'ancien : la synthèse retrouve tout.
  const context = await browser.newContext();
  const reopened = await context.newPage();
  await reopened.goto("/");
  await reopened.getByRole("link", { name: "Parcours complet" }).click();
  await expect(status(reopened)).toHaveText("Tous les résultats sont à jour");
  const row = (name: string | RegExp) => reopened.getByRole("row", { name });
  await expect(row(/^Dernière simulation À jour/)).toBeVisible();
  await expect(row(/^Avec un noisetier À jour/)).toBeVisible();
  const variant = row(/^Avec un noisetier, T\+10 Terminé À jour Calcul actuel/);
  const reference = row(/^Jardin actuel, T\+5 Terminé À jour Calcul actuel/);
  await expect(variant).toHaveCount(1);
  await reopened.screenshot({ path: test.info().outputPath("synthese.png"), fullPage: true });

  // Le lien ouvre ce rendu-là, pas seulement le dernier.
  await reference.getByRole("link").click();
  await expect(status(reopened)).toHaveText("Scène chargée : 1 plante");
  await expect(reopened.getByRole("heading", { name: "Jardin actuel, T+5" })).toBeVisible();

  // Le jardin change : tout est signalé, puis refait en une fois.
  await reopened.getByRole("link", { name: "2. Plantes" }).click();
  await reopened.getByRole("button", { name: "Bouleau verruqueux 1" }).click();
  await reopened.getByLabel("Hauteur (m)").fill("9");
  await reopened.getByRole("button", { name: "Enregistrer les plantes" }).click();
  await expect(status(reopened)).toHaveText("Plantes enregistrées");
  await reopened.getByRole("link", { name: "Synthèse" }).click();
  await expect(status(reopened)).toHaveText("Certains résultats sont à refaire.");
  await expect(row(/À refaire : jardin modifié/)).toHaveCount(4);
  await reopened.screenshot({ path: test.info().outputPath("perimee.png"), fullPage: true });
  await reopened.getByRole("button", { name: "Tout recalculer" }).click();
  await expect(status(reopened)).toHaveText("Tous les résultats sont à jour");
  await expect(variant).toHaveCount(1);
  await expect(reference).toHaveCount(1);
  await expect(row(/Terminé Remplacé par un plus récent Calcul remplacé depuis/)).toHaveCount(2);
  await expect(reopened.getByText("Simulations précédentes (1)")).toBeVisible();
  await context.close();
});
