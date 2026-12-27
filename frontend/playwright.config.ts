import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig, devices } from "@playwright/test";

// Ports et données dédiés : les tests ne touchent jamais aux projets de `make dev`.
const api = "http://127.0.0.1:8100";
const web = "http://127.0.0.1:5174";
const dist = "node_modules/.e2e-dist";

// 3D dessinée par le processeur : même résultat ici et en CI, sans carte graphique.
const launchOptions = { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] };

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  use: { baseURL: web, trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], launchOptions } }],
  webServer: [
    {
      command: "uv run uvicorn --factory app.main:create_app --port 8100",
      cwd: "../backend",
      url: `${api}/api/health`,
      env: {
        GARDEN_DATA_DIR: join(tmpdir(), `garden-builder-e2e-${Date.now()}`),
        // Pas de modèle vocal à charger pendant les tests.
        GARDEN_TRANSCRIPTION: "off",
      },
    },
    {
      // Version compilée, dans un dossier à part : fonctionne même si `make dev` tourne.
      command: `npx vite build --outDir ${dist} && npx vite preview --outDir ${dist} --port 5174`,
      url: web,
      env: { API_URL: api },
    },
  ],
});
