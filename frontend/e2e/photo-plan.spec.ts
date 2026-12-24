import { fileURLToPath } from "node:url";
import { expect, type Page, test } from "@playwright/test";

// Vue du dessus de 800 × 600 px, 80 px par mètre : parcelle de 8 × 6 m.
const PHOTO = fileURLToPath(new URL("./fixtures/jardin.png", import.meta.url));

async function photoPosition(page: Page, x: number, y: number) {
  const canvas = page.getByTestId("photo-canvas");
  await page.getByTestId("photo-viewport").scrollIntoViewIfNeeded();
  const box = (await canvas.boundingBox())!;
  return { x: box.x + (x / 800) * box.width, y: box.y + (y / 600) * box.height };
}

async function clickPhoto(page: Page, points: [number, number][]) {
  for (const point of points) {
    const { x, y } = await photoPosition(page, ...point);
    await page.mouse.click(x, y);
  }
}

async function createGarden(page: Page, name: string) {
  await page.goto("/");
  await page.getByLabel("Nom du jardin").fill(name);
  await page.getByRole("button", { name: "Créer le jardin" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(name);
}

const save = (page: Page) => page.getByRole("button", { name: "Enregistrer le plan" });

test("une photo devient un plan métrique, retrouvé après rechargement", async ({ page }) => {
  await createGarden(page, "Jardin de démonstration");
  await page.getByLabel("Importer une photo du jardin").setInputFiles(PHOTO);
  await expect(page.getByAltText("Photo du jardin")).toBeVisible();

  await clickPhoto(page, [[80, 540], [720, 540], [720, 60], [120, 100]]);
  await expect(save(page)).toBeDisabled();
  await page.getByRole("button", { name: "Échelle", exact: true }).click();
  await clickPhoto(page, [[80, 540], [720, 540]]);
  await page.getByLabel("Distance de l'échelle (m)").fill("8");
  await page.getByLabel("Nord (°)").fill("30");
  await page.getByRole("button", { name: "+ Pelouse" }).click();
  await clickPhoto(page, [[80, 540], [400, 540], [400, 300], [80, 300]]);

  // Corrige le dernier coin du contour en le faisant glisser.
  await page.getByRole("button", { name: "Contour" }).click();
  const from = await photoPosition(page, 120, 100);
  const to = await photoPosition(page, 80, 60);
  await page.mouse.move(from.x, from.y);
  await page.mouse.down();
  await page.mouse.move(to.x, to.y, { steps: 4 });
  await page.mouse.up();

  await save(page).click();
  await expect(page.getByRole("status")).toHaveText("Plan enregistré");

  const id = page.url().split("/").pop();
  const { plan } = await (await page.request.get(`/api/projects/${id}`)).json();
  const expected = [[0, 0], [8, 0], [8, 6], [0, 6]];
  expect(plan.parcel.boundary).toHaveLength(4);
  plan.parcel.boundary.flat().forEach((value: number, i: number) => {
    expect(Math.abs(value - expected.flat()[i]!)).toBeLessThan(0.05);
  });
  expect(plan.parcel.north_angle_deg).toBe(30);
  expect(plan.parcel.zones[0].type).toBe("lawn");

  const caption = await page.locator("figcaption").textContent();
  await page.goto("/");
  await page.getByRole("link", { name: "Jardin de démonstration" }).click();
  await page.reload();
  await expect(page.getByRole("img", { name: "Plan 2D de la parcelle" })).toBeVisible();
  await expect(page.locator("figcaption")).toHaveText(caption!);
  await expect(page.getByLabel("Nord (°)")).toHaveValue("30");
  await expect(page.getByText(/^Pelouse : 1[12],\d m²$/)).toBeVisible();
  const loaded = await page
    .getByAltText("Photo du jardin")
    .evaluate((image: HTMLImageElement) => image.decode().then(() => image.naturalWidth));
  expect(loaded).toBe(800);
  await page.screenshot({ path: test.info().outputPath("plan.png"), fullPage: true });
});

test("on zoome, on déplace la photo et on mesure une distance", async ({ page }) => {
  await createGarden(page, "Zoom et mesure");
  await page.getByLabel("Importer une photo du jardin").setInputFiles(PHOTO);
  await expect(page.getByAltText("Photo du jardin")).toBeVisible();
  await page.getByRole("button", { name: "Mesurer" }).click();
  await expect(page.getByText("Fixez d'abord l'échelle")).toBeVisible();

  await page.getByRole("button", { name: "Échelle", exact: true }).click();
  await clickPhoto(page, [[80, 540], [720, 540]]);
  await page.getByLabel("Distance de l'échelle (m)").fill("8");
  await page.getByRole("button", { name: "Mesurer" }).click();

  // La loupe est centrée sur le point survolé.
  const hovered = await photoPosition(page, 200, 150);
  await page.mouse.move(hovered.x, hovered.y);
  const viewBox = await page.getByTestId("loupe").locator("svg").first().getAttribute("viewBox");
  const [left, top, width, height] = viewBox!.split(" ").map(Number);
  expect(Math.abs(left! + width! / 2 - 200)).toBeLessThan(1);
  expect(Math.abs(top! + height! / 2 - 150)).toBeLessThan(1);

  // Le zoom garde sous le curseur le point visé.
  const center = await photoPosition(page, 400, 300);
  // Le curseur est arrondi au pixel : on suit le point de la photo réellement visé.
  const target = { x: Math.round(center.x), y: Math.round(center.y) };
  const box = (await page.getByTestId("photo-canvas").boundingBox())!;
  const aimed = [
    ((target.x - box.x) / box.width) * 800,
    ((target.y - box.y) / box.height) * 600,
  ] as const;
  await page.mouse.move(target.x, target.y);
  await page.keyboard.down("Control");
  await page.mouse.wheel(0, -300);
  await page.keyboard.up("Control");
  await expect(page.getByText("448 %")).toBeVisible();
  const zoomed = await photoPosition(page, ...aimed);
  expect(Math.hypot(zoomed.x - target.x, zoomed.y - target.y)).toBeLessThan(2);

  // Glisser la photo la déplace sans poser de point.
  await page.mouse.move(target.x, target.y);
  await page.mouse.down();
  await page.mouse.move(target.x + 60, target.y + 30, { steps: 5 });
  await expect(page.getByTestId("loupe")).toHaveCount(0);
  await page.mouse.up();
  const moved = await photoPosition(page, ...aimed);
  expect(moved.x - zoomed.x).toBeCloseTo(60, 0);
  expect(moved.y - zoomed.y).toBeCloseTo(30, 0);
  await expect(page.locator(".handle")).toHaveCount(0);

  await clickPhoto(page, [[380, 300], [420, 300]]);
  await expect(page.getByText(/^Distance mesurée : 0,(49|50|51) m$/)).toBeVisible();

  await page.getByRole("button", { name: "Photo entière" }).click();
  await clickPhoto(page, [[80, 60]]);
  await expect(page.locator(".handle")).toHaveCount(1);
  await clickPhoto(page, [[80, 540]]);
  await expect(page.getByText(/^Distance mesurée : (5,9\d|6,0\d) m$/)).toBeVisible();
});

test("un contour croisé est refusé avec une explication", async ({ page }) => {
  await createGarden(page, "Contour croisé");
  await page.getByLabel("Importer une photo du jardin").setInputFiles(PHOTO);
  await clickPhoto(page, [[80, 540], [720, 60], [720, 540], [80, 60]]);
  await page.getByRole("button", { name: "Échelle", exact: true }).click();
  await clickPhoto(page, [[80, 540], [720, 540]]);
  await page.getByLabel("Distance de l'échelle (m)").fill("8");
  await save(page).click();

  await expect(page.getByRole("alert")).toContainText("Le contour se croise");
  await expect(page.getByRole("status")).toHaveText("Modifications non enregistrées");
});

test("un fichier qui n'est pas une photo est refusé", async ({ page }) => {
  await createGarden(page, "Mauvais fichier");
  await page
    .getByLabel("Importer une photo du jardin")
    .setInputFiles({ name: "notes.png", mimeType: "image/png", buffer: Buffer.from("texte") });

  await expect(page.getByRole("alert")).toContainText("Photo illisible");
});

test("une API indisponible est signalée", async ({ page }) => {
  await page.route("**/api/projects", (route) => route.abort());
  await page.goto("/");

  await expect(page.getByRole("alert")).toContainText("API injoignable");
});
