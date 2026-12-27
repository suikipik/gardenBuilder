import { expect, test } from "@playwright/test";
import { clickPhoto, createGarden, drawParcel, save } from "./helpers";

/** Dalle fictive de 100 m autour de 46,5° N, 3° E : le sol monte de 20 cm par mètre vers le nord. */
function slope(): Buffer {
  const rows = Array.from({ length: 100 }, (_, row) =>
    Array(100)
      .fill((150 + 0.2 * (99 - row)).toFixed(2))
      .join(" "),
  );
  const header = ["ncols 100", "nrows 100", "xllcorner 699950", "yllcorner 6599950", "cellsize 1"];
  return Buffer.from([...header, "NODATA_value -99999", ...rows].join("\n"));
}

test("un relief importé se voit sur le plan et en 3D", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    if (/THREE|WebGL.*error|shader/i.test(message.text())) problems.push(message.text());
  });
  await createGarden(page, "Jardin en pente");
  await drawParcel(page);
  await page.getByRole("button", { name: "+ Mare" }).click();
  await clickPhoto(page, [[480, 460], [640, 460], [640, 340], [480, 340]]);
  await page.getByLabel("Du sol à la surface de l'eau (m)").fill("0.8");
  await page.getByRole("button", { name: "+ Ruisseau" }).click();
  await clickPhoto(page, [[160, 500], [160, 100]]);
  // Tracé en montant : le courant est à inverser.
  await page.getByRole("button", { name: "Inverser le sens du courant" }).click();
  await save(page).click();
  const status = page.getByRole("status").filter({ visible: true });
  await expect(status).toHaveText("Plan enregistré");
  await expect(page.getByText("Sans relief, le jardin est plat.")).toBeVisible();

  await page.getByText("Importer un relief").click();
  const files = page.getByLabel("Fichiers de relief (.asc)");
  await files.setInputFiles({ name: "a.asc", mimeType: "text/plain", buffer: Buffer.from("non") });
  // Coins du bas, espacés de 8 m, puis coin en haut à gauche, à 6 m.
  await page
    .getByLabel("Points GPS, un par ligne")
    .fill("46.500000, 3.0000000 portail\n46.500000, 3.0001042\n46.500054, 3.0000000 mur");
  const submit = page.getByRole("button", { name: "Importer le relief" });
  await expect(submit).toBeDisabled();
  await page.getByRole("button", { name: "1. portail" }).click();
  await clickPhoto(page, [[80, 540], [720, 540], [80, 60]]);
  await expect(page.getByRole("button", { name: "3. mur ✓" })).toBeVisible();
  await submit.click();
  await expect(page.getByRole("alert")).toContainText("Relief illisible");

  await files.setInputFiles({ name: "b.asc", mimeType: "text/plain", buffer: slope() });
  await submit.click();
  await expect(page.getByText(/Écart de calage : 0,[01] m/)).toBeVisible();
  const contours = page.locator(".contours path").filter({ visible: true });
  // Environ 9 m de dénivelé avec les abords, une courbe tous les 0,5 m.
  expect(await contours.count()).toBeGreaterThan(14);
  await page.screenshot({ path: test.info().outputPath("plan.png"), fullPage: true });
  await page.getByLabel(/^Courbes de niveau/).filter({ visible: true }).uncheck();
  await expect(contours).toHaveCount(0);

  // Le relief est retrouvé après rechargement, avec l'eau et le sens du courant.
  await page.reload();
  await expect(page.getByText(/Écart de calage/)).toBeVisible();
  const id = /projects\/([\w-]+)/.exec(page.url())![1];
  const api = `/api/projects/${id}`;
  const { plan } = await (await page.request.get(api)).json();
  expect(plan.parcel.zones[0].water_drop_m).toBe(0.8);
  const [[, upstream], [, downstream]] = plan.parcel.watercourses[0].path;
  expect(upstream).toBeGreaterThan(downstream);
  expect(JSON.stringify(plan)).not.toContain("portail");

  await page.getByRole("link", { name: "2. Plantes" }).click();
  await page.getByLabel("Espèce à placer").selectOption("Jonc diffus");
  await page.getByRole("button", { name: "Placer sur la photo" }).click();
  await clickPhoto(page, [[400, 200]]);
  await page.getByRole("button", { name: "Enregistrer les plantes" }).click();
  await expect(status).toHaveText("Plantes enregistrées");
  await page.getByRole("link", { name: "3. Évolution" }).click();
  await page.getByRole("button", { name: "Lancer la simulation" }).click();
  await expect(status).toHaveText("Simulation à jour");
  await expect(page.getByText("Les ombres sont calculées sur un sol plat")).toBeVisible();

  await page.getByRole("link", { name: "5. 3D" }).click();
  await page.getByRole("button", { name: "Générer la scène 3D" }).click();
  await expect(status).toHaveText("Scène chargée : 1 plante");
  const canvas = page.locator(".scene canvas");
  const wide = await canvas.screenshot();
  await page.screenshot({ path: test.info().outputPath("relief.png"), fullPage: true });
  await page.getByLabel("Voir de près").selectOption("1. Jonc diffus 1");
  expect((await canvas.screenshot()).equals(wide)).toBe(false);
  expect(problems).toEqual([]);

  await page.getByRole("link", { name: "1. Plan" }).click();
  await page.getByRole("button", { name: "Supprimer le relief" }).click();
  await expect(page.getByText("Sans relief, le jardin est plat.")).toBeVisible();
});
