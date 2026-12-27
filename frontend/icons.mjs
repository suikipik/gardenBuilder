// Dessine les icônes PNG de l'appli à partir de public/logo.svg : `node icons.mjs`.
import { readFile } from "node:fs/promises";
import { chromium } from "@playwright/test";

const logo = await readFile("public/logo.svg", "utf8");
const browser = await chromium.launch();
for (const size of [192, 512]) {
  const page = await browser.newPage({ viewport: { width: size, height: size } });
  await page.setContent(`<style>body{margin:0}svg{display:block;width:100vw}</style>${logo}`);
  await page.screenshot({ path: `public/logo-${size}.png` });
}
await browser.close();
