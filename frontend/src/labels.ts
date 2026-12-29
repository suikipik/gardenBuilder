import type {
  Alert,
  PlantKind,
  RenderStatus,
  SimulationParameters,
  ThicketSpecies,
  Zone,
  ZoneType,
} from "./api";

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

/** Au pluriel : une zone, pas un pied. `height_m` : hauteur courante, celle du catalogue. */
export const THICKETS: Record<ThicketSpecies, { label: string; height_m: number }> = {
  "rubus-fruticosus": { label: "Ronces", height_m: 1.2 },
  "juncus-effusus": { label: "Joncs", height_m: 0.8 },
  "pteridium-aquilinum": { label: "Fougères", height_m: 1.2 },
  "cytisus-scoparius": { label: "Genêts", height_m: 1.8 },
  "ulex-europaeus": { label: "Ajoncs", height_m: 1.5 },
};

export const THICKET_SPECIES = Object.keys(THICKETS) as ThicketSpecies[];

type ZoneKind = Pick<Zone, "type" | "species_id">;

export const zoneLabel = ({ type, species_id }: ZoneKind) =>
  species_id ? THICKETS[species_id].label : ZONE_LABELS[type];

/** Classes CSS qui donnent sa couleur à une zone. */
export const zoneClass = ({ type, species_id }: ZoneKind) =>
  species_id ? `${type} ${species_id}` : type;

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

/** Positions du soleil proposées, approximatives pour la France. */
export const SUNS: (SimulationParameters & { label: string })[] = [
  { label: "Midi, printemps ou automne", sun_azimuth_deg: 180, sun_elevation_deg: 43 },
  { label: "Midi, été", sun_azimuth_deg: 180, sun_elevation_deg: 66 },
  { label: "Midi, hiver", sun_azimuth_deg: 180, sun_elevation_deg: 20 },
  { label: "Matin, printemps ou automne", sun_azimuth_deg: 125, sun_elevation_deg: 29 },
  { label: "Après-midi, printemps ou automne", sun_azimuth_deg: 235, sun_elevation_deg: 29 },
];

export const horizonLabel = (years: number) => (years === 0 ? "Aujourd'hui" : `T+${years}`);

export const RENDER_STATUS_LABELS: Record<RenderStatus, string> = {
  queued: "En attente",
  running: "En cours",
  completed: "Terminé",
  failed: "En erreur",
};

export const isPending = ({ status }: { status: RenderStatus }) =>
  status === "queued" || status === "running";

export const REFERENCE = "Jardin actuel";

export const renderTitle = (render: {
  scenario_name: string | null;
  horizon_years: number;
  animated: boolean;
}) =>
  `${render.scenario_name ?? REFERENCE}, ${
    render.animated
      ? `croissance sur ${render.horizon_years} ans`
      : horizonLabel(render.horizon_years)
  }`;

/** Moment d'une croissance animée : aujourd'hui, puis le nombre d'années entières écoulées. */
export function yearLabel(years: number): string {
  // Une lecture s'arrête parfois un cheveu avant l'année pleine.
  const full = Math.floor(years + 1e-6);
  return full === 0 ? "Aujourd'hui" : `Dans ${full} an${full > 1 ? "s" : ""}`;
}

const MONTHS = [
  "janvier",
  "février",
  "mars",
  "avril",
  "mai",
  "juin",
  "juillet",
  "août",
  "septembre",
  "octobre",
  "novembre",
  "décembre",
];

/** `month` : mois écoulés depuis le 1er janvier. */
export const monthLabel = (month: number) => MONTHS[Math.min(11, Math.floor(month + 1e-6))];

/**
 * Mois suivi de la phase du jardin. Le repos, la pousse et l'automne sont une indication générale,
 * car leurs dates varient selon l'espèce ; `blooming` vient des plantes affichées.
 */
export function phaseLabel(month: number, blooming: boolean): string {
  const phase = month < 3 || month >= 11 ? "repos" : month < 8 ? "pousse" : "automne";
  const flowers = phase === "repos" ? "floraison" : `${phase} et floraison`;
  return `${monthLabel(month)} (${blooming ? flowers : phase})`;
}

/** Moment d'une croissance animée avec saisons : chaque année va de janvier à décembre. */
export function seasonLabel(years: number, last: number, blooming: boolean): string {
  if (years >= last - 1e-6) return yearLabel(last);
  const full = Math.floor(years + 1e-6);
  return `Année ${full + 1}, ${phaseLabel(Math.max(0, years - full) * 12, blooming)}`;
}

/** Phrase expliquant une alerte. `nameOf` donne le numéro et le nom d'une plante. */
export function describeAlert(alert: Alert, nameOf: (id: string) => string): string {
  const names = alert.plant_ids.map(nameOf).join(" et ");
  const { distance_m: d } = alert;
  const distance = d < 0.05 ? "moins de 0,1 m" : `${formatNumber(d)} m`;
  switch (alert.code) {
    case "CROWN_OVERLAP":
      return `${names} : les couronnes se recouvrent sur ${distance}.`;
    case "CROWNS_TOO_CLOSE":
      return `${names} : il reste ${distance} entre les couronnes.`;
    case "OUT_OF_PARCEL":
      return `${names} : la couronne dépasse de la parcelle de ${distance}.`;
  }
}
