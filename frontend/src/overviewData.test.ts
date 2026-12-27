import { expect, it } from "vitest";
import type { Overview, RenderOverview } from "./api";
import { needsReplay, renderFreshness, renderProblems } from "./overviewData";

const RENDER: RenderOverview = {
  render_id: "r1",
  status: "completed",
  created_at: "2026-12-27T10:00:00Z",
  scenario_id: "s1",
  scenario_name: "Avec un chêne",
  animated: false,
  horizon_years: 5,
  input_revision: 3,
  engine_version: "0.1.0",
  generator_version: "0.1.0",
  asset_catalog_version: "0.1.0",
  changes: [],
  source_simulation_id: "sim",
  source: "current",
  scene: "ok",
  error: null,
};

const overview = (renders: RenderOverview[]): Overview => ({
  revision: 3,
  versions: { api: "0", engine: "0", generator: "0", asset_catalog: "0" },
  simulations: [],
  scenarios: [],
  renders,
});

it("ne demande pas de refaire un ancien rendu, même si le scénario a été renommé", () => {
  const old = { ...RENDER, scenario_name: "Ancien nom", source: "superseded" } as const;
  expect(renderFreshness([RENDER, old]).map(({ state }) => state)).toEqual(["current", "replaced"]);
  expect(needsReplay(overview([RENDER, old]))).toBe(false);
});

it("explique pourquoi le dernier rendu est à refaire", () => {
  const changed: RenderOverview = { ...RENDER, changes: ["GARDEN", "ENGINE"] };
  const superseded: RenderOverview = { ...RENDER, source: "superseded" };
  expect(renderFreshness([changed])[0]!.label).toBe("À refaire : jardin modifié, nouveau moteur");
  expect(renderFreshness([superseded])[0]!.label).toBe("À refaire : calcul relancé depuis");
  expect(needsReplay(overview([superseded]))).toBe(true);
});

it("signale un lien rompu ou un fichier abîmé", () => {
  expect(renderProblems(RENDER)).toEqual([]);
  expect(renderProblems({ ...RENDER, source: "missing", scene: "altered" })).toHaveLength(2);
  expect(needsReplay(overview([{ ...RENDER, scene: "missing" }]))).toBe(true);
});
