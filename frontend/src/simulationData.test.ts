import { expect, it } from "vitest";
import type { Alert, HorizonState, Species } from "./api";
import { formatDifference, formatMetric, METRICS, newAlerts, plantingSize } from "./simulationData";

const metrics: HorizonState["metrics"] = {
  parcel_area_m2: 200,
  covered_area_m2: 50,
  shaded_area_m2: 80,
  mean_height_m: 4,
  max_height_m: 6,
  conflict_count: 1,
};
const [covered, , mean, max, conflicts] = METRICS as [
  (typeof METRICS)[0],
  (typeof METRICS)[0],
  (typeof METRICS)[0],
  (typeof METRICS)[0],
  (typeof METRICS)[0],
];

it("affiche une surface avec sa part de la parcelle", () => {
  expect(formatMetric(covered, metrics)).toBe("50,0\u00a0m² (25\u00a0%)");
  expect(formatMetric(conflicts, metrics)).toBe("1");
});

it("affiche un écart signé entre la référence et la variante", () => {
  const variant = { ...metrics, covered_area_m2: 62.34, mean_height_m: 3.5, conflict_count: 3 };
  expect(formatDifference(covered, metrics, variant)).toBe("+12,3\u00a0m²");
  expect(formatDifference(mean, metrics, variant)).toBe("−0,5\u00a0m");
  expect(formatDifference(max, metrics, variant)).toBe("=");
  expect(formatDifference(conflicts, metrics, variant)).toBe("+2");
});

it("ne garde que les alertes ajoutées par la variante", () => {
  const alert = (code: Alert["code"], ...plant_ids: string[]): Alert => ({
    code,
    severity: "info",
    plant_ids,
    distance_m: 1,
  });
  const known = alert("CROWN_OVERLAP", "a", "b");
  const added = [alert("CROWN_OVERLAP", "a", "c"), alert("OUT_OF_PARCEL", "c")];
  expect(newAlerts([known], [known, ...added])).toEqual(added);
});

it("propose une taille de plantation aux proportions du catalogue", () => {
  const species = (height: number, crown: number) =>
    ({ default_height_m: height, default_crown_diameter_m: crown }) as Species;
  expect(plantingSize(species(10, 7))).toEqual({ height: 1.5, crown: 1.1 });
  expect(plantingSize(species(0.8, 3))).toEqual({ height: 0.8, crown: 3 });
});
