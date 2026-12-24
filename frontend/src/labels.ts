import type { PlantKind, ZoneType } from "./api";

export const ZONE_LABELS: Record<ZoneType, string> = {
  terrace: "Terrasse",
  bed: "Massif",
  lawn: "Pelouse",
  pond: "Mare",
  meadow: "Prairie",
  scrub: "Broussailles",
  path: "Chemin",
  woodland: "Boisement",
};

export const ZONE_TYPES = Object.keys(ZONE_LABELS) as ZoneType[];

export const KIND_LABELS: Record<PlantKind, string> = {
  tree: "Arbres",
  shrub: "Arbustes",
  groundcover: "Zones végétalisées",
};

/** Au singulier, pour la légende. */
export const KIND_LABEL: Record<PlantKind, string> = {
  tree: "Arbre",
  shrub: "Arbuste",
  groundcover: "Zone végétalisée",
};

/** Repère d'une zone ou d'un ruisseau : A, B… Z, AA, AB… Les plantes, elles, sont numérotées. */
export function letter(index: number): string {
  const last = String.fromCharCode(65 + (index % 26));
  return index < 26 ? last : letter(Math.floor(index / 26) - 1) + last;
}

export const formatNumber = (value: number, digits = 1) =>
  value.toLocaleString("fr-FR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
