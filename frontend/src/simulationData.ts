/** Mise en forme des résultats de simulation, commune à l'évolution et aux scénarios. */

import type { Alert, HorizonState, Simulation, SimulationParameters, Species } from "./api";
import { formatNumber, SUNS } from "./labels";

type Metrics = HorizonState["metrics"];

export interface Metric {
  label: string;
  value: (metrics: Metrics) => number;
  unit: "m²" | "m" | "";
}

export const METRICS: Metric[] = [
  { label: "Surface couverte", value: (m) => m.covered_area_m2, unit: "m²" },
  { label: "Ombre indicative", value: (m) => m.shaded_area_m2, unit: "m²" },
  { label: "Hauteur moyenne", value: (m) => m.mean_height_m, unit: "m" },
  { label: "Hauteur maximale", value: (m) => m.max_height_m, unit: "m" },
  { label: "Couronnes qui se recouvrent (paires)", value: (m) => m.conflict_count, unit: "" },
];

function withUnit(value: number, unit: Metric["unit"]): string {
  return unit ? `${formatNumber(value)}\u00a0${unit}` : String(value);
}

/** Les surfaces sont suivies de leur part de la parcelle. */
export function formatMetric({ value, unit }: Metric, metrics: Metrics): string {
  const text = withUnit(value(metrics), unit);
  if (unit !== "m²") return text;
  const share = (100 * value(metrics)) / metrics.parcel_area_m2;
  return `${text} (${formatNumber(share, 0)}\u00a0%)`;
}

/** Écart signé entre la variante et la référence ; « = » s'il est nul une fois arrondi. */
export function formatDifference(
  { value, unit }: Metric,
  reference: Metrics,
  variant: Metrics,
): string {
  const difference = value(variant) - value(reference);
  if (Math.abs(difference) < 0.05) return "=";
  return `${difference > 0 ? "+" : "−"}${withUnit(Math.abs(difference), unit)}`;
}

const alertKey = ({ code, plant_ids }: Alert) => [code, ...plant_ids].join(" ");

/** Alertes de la variante absentes de la référence. */
export function newAlerts(reference: Alert[], variant: Alert[]): Alert[] {
  const known = new Set(reference.map(alertKey));
  return variant.filter((alert) => !known.has(alertKey(alert)));
}

export const usesSun = (used: SimulationParameters, sun: SimulationParameters) =>
  used.sun_azimuth_deg === sun.sun_azimuth_deg && used.sun_elevation_deg === sun.sun_elevation_deg;

/** Rang du soleil utilisé dans `SUNS`, ou le premier par défaut. */
export const sunIndex = (used?: SimulationParameters) =>
  Math.max(0, used ? SUNS.findIndex((sun) => usesSun(used, sun)) : 0);

/** Plantes d'une simulation, avec leurs dimensions à un horizon donné. */
export function plantsAt({ inventory }: Simulation, { plants }: HorizonState, catalog: Species[]) {
  return inventory.plants.map((plant, index) => ({
    ...plant,
    ...plants[index]!,
    kind: catalog.find(({ id }) => id === plant.species_id)?.kind ?? ("tree" as const),
  }));
}

/** Donne le numéro et le nom d'une plante de la simulation. */
export function plantNamer({ inventory }: Simulation) {
  return (id: string) => {
    const index = inventory.plants.findIndex((plant) => plant.id === id);
    return `${index + 1}. ${inventory.plants[index]?.name}`;
  };
}

/** Au-delà, on ne plante guère : la taille du catalogue est celle d'une plante installée. */
const PLANTING_HEIGHT_M = 1.5;

/** Dimensions proposées pour une plante à planter, aux proportions du catalogue. */
export function plantingSize(species: Species): { height: number; crown: number } {
  const height = Math.min(species.default_height_m, PLANTING_HEIGHT_M);
  const crown = (species.default_crown_diameter_m * height) / species.default_height_m;
  return { height, crown: Math.round(crown * 10) / 10 };
}
