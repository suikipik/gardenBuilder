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

export const formatNumber = (value: number, digits = 1) =>
  value.toLocaleString("fr-FR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
