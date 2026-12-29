import type { Calibration, Point } from "./geometry";

export type ZoneType =
  | "terrace"
  | "bed"
  | "lawn"
  | "pond"
  | "meadow"
  | "scrub"
  | "path"
  | "woodland";

/** Espèce dominante d'une zone de broussailles. */
export type ThicketSpecies =
  | "rubus-fruticosus"
  | "juncus-effusus"
  | "pteridium-aquilinum"
  | "cytisus-scoparius"
  | "ulex-europaeus";

export type PlantKind = "tree" | "shrub" | "groundcover";

export interface Species {
  id: string;
  name: string;
  latin_name: string | null;
  kind: PlantKind;
  default_height_m: number;
  default_crown_diameter_m: number;
  mature_height_m: number;
  mature_crown_diameter_m: number;
  growth_rate_per_year: number;
}

export interface Plant {
  id: string;
  species_id: string;
  name: string;
  position_m: Point;
  height_m: number;
  crown_diameter_m: number;
  confidence: number;
  source: "manual";
}

export interface InventoryInput {
  schema_version: "1.0";
  plants: Plant[];
}

export interface Watercourse {
  id: string;
  /** De l'amont vers l'aval. */
  path: Point[];
  width_m: number;
  /** Hauteur entre le sol voisin et l'eau ; valeur courante si absente. */
  water_drop_m?: number | null;
}

export interface Zone {
  id: string;
  type: ZoneType;
  polygon: Point[];
  /** Pour une mare seulement. */
  water_drop_m?: number | null;
  /** Pour des broussailles seulement. Sans hauteur, la 3D prend une valeur courante. */
  species_id?: ThicketSpecies | null;
  height_m?: number | null;
}

/** Relief : grille de hauteurs, ligne par ligne de bas en haut du plan. */
export interface Terrain {
  origin_m: Point;
  spacing_m: number;
  /** Relatives au point le plus bas. */
  heights_m: number[][];
  source: string;
  imported_on: string;
  fit_error_m: number;
}

export interface ParcelInput {
  schema_version: "1.0";
  units: "m";
  north_angle_deg: number;
  boundary: Point[];
  zones: Zone[];
  watercourses: Watercourse[];
}

export interface Parcel extends ParcelInput {
  terrain?: Terrain | null;
}

export interface PlanInput {
  calibration: Calibration;
  parcel: ParcelInput;
}

export interface Photo {
  id: string;
  width_px: number;
  height_px: number;
}

export interface ProjectSummary {
  id: string;
  name: string;
  updated_at: string;
  revision: number;
}

export interface ProjectListItem extends ProjectSummary {
  has_plan: boolean;
}

export interface Project extends ProjectSummary {
  photo: Photo | null;
  plan: { calibration: Calibration; parcel: Parcel & { parcel_id: string } } | null;
  inventory: InventoryInput;
}

export interface SimulationParameters {
  /** Direction du soleil, dans le sens horaire depuis le nord. */
  sun_azimuth_deg: number;
  sun_elevation_deg: number;
}

export interface Alert {
  code: "CROWN_OVERLAP" | "CROWNS_TOO_CLOSE" | "OUT_OF_PARCEL";
  severity: "info" | "warning";
  plant_ids: string[];
  distance_m: number;
}

export interface HorizonState {
  /** 0 : état actuel. */
  horizon_years: number;
  plants: {
    plant_id: string;
    height_m: number;
    crown_diameter_m: number;
    shadow_offset_m: Point;
  }[];
  metrics: {
    parcel_area_m2: number;
    covered_area_m2: number;
    shaded_area_m2: number;
    mean_height_m: number;
    max_height_m: number;
    conflict_count: number;
  };
  alerts: Alert[];
}

export interface Simulation {
  simulation_id: string;
  engine_version: string;
  input_revision: number;
  created_at: string;
  parameters: SimulationParameters;
  /** Copie des entrées au moment du calcul. */
  parcel: Parcel;
  inventory: InventoryInput;
  states: HorizonState[];
  /** Une valeur par an ; absent des calculs antérieurs au moteur 0.2.0. */
  growth?: PlantGrowth[] | null;
}

export interface PlantGrowth {
  plant_id: string;
  height_m: number[];
  crown_diameter_m: number[];
}

export interface ScenarioInput {
  name: string;
  candidate: Plant;
  parameters: SimulationParameters;
}

export interface Scenario extends ScenarioInput {
  scenario_id: string;
  /** Même jardin, même soleil : seule la candidate distingue les deux simulations. */
  reference: Simulation;
  variant: Simulation;
}

export type RenderStatus = "queued" | "running" | "completed" | "failed";

export interface Render {
  render_id: string;
  project_id: string;
  status: RenderStatus;
  created_at: string;
  spec: {
    source_simulation_id: string;
    scenario_id: string | null;
    scenario_name: string | null;
    engine_version: string;
    input_revision: number;
    horizon_years: number;
    sun: SimulationParameters;
    parcel: Parcel;
    plants: {
      plant_id: string;
      name: string;
      position_m: Point;
      height_m: number;
      crown_diameter_m: number;
    }[];
    /** Présent si la scène est animée, d'aujourd'hui à l'horizon. */
    growth?: PlantGrowth[] | null;
  };
  manifest: {
    artifacts: { type: "scene"; path: string; size_bytes: number }[];
    error: { code: string; message: string } | null;
    generator_version: string;
    asset_catalog_version: string;
  } | null;
}

/** Ce qui a changé depuis un calcul. */
export type Change = "GARDEN" | "ENGINE" | "GENERATOR" | "ASSETS";

/** Résultat d'une simulation, réduit à son horizon le plus lointain. */
export interface ResultOverview {
  simulation_id: string;
  created_at: string;
  input_revision: number;
  engine_version: string;
  changes: Change[];
  horizon_years: number;
  metrics: HorizonState["metrics"];
  alert_count: number;
}

export interface RenderOverview {
  render_id: string;
  status: RenderStatus;
  created_at: string;
  scenario_id: string | null;
  scenario_name: string | null;
  horizon_years: number;
  animated: boolean;
  input_revision: number;
  engine_version: string;
  generator_version: string | null;
  asset_catalog_version: string | null;
  changes: Change[];
  source_simulation_id: string;
  source: "current" | "superseded" | "missing";
  scene: "ok" | "missing" | "altered" | null;
  error: { code: string; message: string } | null;
}

export interface Overview {
  revision: number;
  versions: { api: string; engine: string; generator: string; asset_catalog: string };
  /** Du plus récent au plus ancien, comme les scénarios et les rendus. */
  simulations: ResultOverview[];
  scenarios: { scenario_id: string; name: string; variant: ResultOverview }[];
  renders: RenderOverview[];
}

function errorMessage(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && typeof detail[0]?.msg === "string") {
    return detail[0].msg.replace(/^Value error, /, "");
  }
  return `L'API a répondu avec une erreur (HTTP ${status}).`;
}

/** Réponse d'erreur de l'API, à distinguer d'une coupure du réseau. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch (error) {
    if (init?.signal?.aborted) throw error;
    throw new Error("API injoignable. Vérifiez que le serveur est lancé.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(errorMessage(body?.detail, response.status), response.status);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export const listProjects = (signal?: AbortSignal) =>
  request<ProjectListItem[]>("/projects", { signal });

export const getProject = (id: string, signal?: AbortSignal) =>
  request<Project>(`/projects/${encodeURIComponent(id)}`, { signal });

export const createProject = (name: string) =>
  request<Project>("/projects", json("POST", { name }));

export const savePlan = (id: string, plan: PlanInput) =>
  request<Project>(`/projects/${id}/plan`, json("PUT", plan));

export interface ControlPoint {
  latitude_deg: number;
  longitude_deg: number;
  position_m: Point;
}

/** Calage GPS du jardin ; ses coordonnées restent dans la base du Mac. */
export interface Georeference {
  calibrated_at: string;
  point_count: number;
  fit_error_m: number;
}

export const getGeoreference = (id: string, signal?: AbortSignal) =>
  request<Georeference | null>(`/projects/${id}/georeference`, { signal });

export const saveGeoreference = (id: string, points: ControlPoint[]) =>
  request<Georeference>(`/projects/${id}/georeference`, json("PUT", { control_points: points }));

/** Positions sur le plan, en mètres, de lieux donnés par le GPS. Rien n'est enregistré. */
export const locatePoints = (
  id: string,
  points: Pick<ObservationPosition, "latitude_deg" | "longitude_deg">[],
) =>
  request<Point[]>(`/projects/${id}/georeference/locate`, {
    ...json("POST", {
      points: points.map(({ latitude_deg, longitude_deg }) => ({ latitude_deg, longitude_deg })),
    }),
    signal: AbortSignal.timeout(10_000),
  });

/** Ici, les points GPS ne servent qu'à caler le relief ; l'API ne les enregistre pas. */
export function importTerrain(id: string, files: File[], points: ControlPoint[]) {
  const body = new FormData();
  for (const file of files) body.append("files", file);
  body.append("control_points", JSON.stringify(points));
  return request<Project>(`/projects/${id}/terrain`, { method: "PUT", body });
}

export const deleteTerrain = (id: string) =>
  request<Project>(`/projects/${id}/terrain`, { method: "DELETE" });

export const saveInventory = (id: string, inventory: InventoryInput) =>
  request<Project>(`/projects/${id}/inventory`, json("PUT", inventory));

export const createSimulation = (id: string, parameters: SimulationParameters) =>
  request<Simulation>(`/projects/${id}/simulations`, json("POST", { parameters }));

export const getLatestSimulation = (id: string, signal?: AbortSignal) =>
  request<Simulation | null>(`/projects/${id}/simulations/latest`, { signal });

export const listScenarios = (id: string, signal?: AbortSignal) =>
  request<Scenario[]>(`/projects/${id}/scenarios`, { signal });

/** Crée un scénario, ou relance celui de `scenarioId`. */
export const saveScenario = (id: string, scenario: ScenarioInput, scenarioId?: string) =>
  scenarioId
    ? request<Scenario>(`/projects/${id}/scenarios/${scenarioId}`, json("PUT", scenario))
    : request<Scenario>(`/projects/${id}/scenarios`, json("POST", scenario));

export const createRender = (
  id: string,
  simulationId: string,
  horizonYears: number,
  animated: boolean,
) =>
  request<Render>(
    `/projects/${id}/renders`,
    json("POST", { source_simulation_id: simulationId, horizon_years: horizonYears, animated }),
  );

export const listRenders = (id: string, signal?: AbortSignal) =>
  request<Render[]>(`/projects/${id}/renders`, { signal });

/** Refait un rendu en erreur, sous un nouvel identifiant. */
export const retryRender = ({ project_id, render_id }: Render) =>
  request<Render>(`/projects/${project_id}/renders/${render_id}/retry`, { method: "POST" });

export const sceneUrl = ({ project_id, render_id }: Render) =>
  `/api/projects/${project_id}/renders/${render_id}/scene`;

export const getOverview = (id: string, signal?: AbortSignal) =>
  request<Overview>(`/projects/${id}/overview`, { signal });

/** Refait simulation, scénarios et rendus sur le jardin actuel. */
export const replay = (id: string) =>
  request<Overview>(`/projects/${id}/replay`, { method: "POST" });

export const listSpecies = (signal?: AbortSignal) => request<Species[]>("/species", { signal });

export function uploadPhoto(id: string, file: File): Promise<Project> {
  const body = new FormData();
  body.append("file", file);
  return request<Project>(`/projects/${id}/photo`, { method: "PUT", body });
}

export const photoUrl = (projectId: string, photo: Photo) =>
  `/api/projects/${projectId}/photo?v=${photo.id}`;

export interface ObservationPosition {
  latitude_deg: number;
  longitude_deg: number;
  accuracy_m: number;
  measured_at: string;
}

/** Direction du téléphone vers la plante, dans le sens horaire depuis le nord. */
export interface ObservationDirection {
  azimuth_deg: number;
  source: "photo" | "compass" | "manual";
}

export interface ObservationAim {
  direction: ObservationDirection | null;
  /** Entre le téléphone et la plante. */
  distance_m: number | null;
}

export interface ObservationInput extends ObservationAim {
  schema_version: "1.0";
  captured_at: string;
  note: string;
  position: ObservationPosition | null;
}

export interface Observation extends ObservationInput {
  observation_id: string;
  project_id: string;
  photos: Photo[];
  audio: { media_type: string; size_bytes: number } | null;
  transcript: {
    status: "pending" | "completed" | "failed";
    text: string;
    error: string | null;
  } | null;
  /** Par identifiant de photo. */
  identifications: Record<string, Identification>;
  /** Par identifiant de photo ; l'emporte sur Pl@ntNet. */
  corrections: Record<string, SpeciesCorrection>;
  processed_at: string | null;
  /** Plantes tirées de ce relevé ; l'une d'elles peut avoir été retirée du plan depuis. */
  plant_ids: string[];
  linked_at: string | null;
  /** Dernier changement d'espèce, de direction ou de distance après l'envoi. */
  edited_at: string | null;
}

/** Propositions de Pl@ntNet, de la plus probable à la moins probable. */
export interface Identification {
  identified_at: string;
  species: { name: string | null; latin_name: string; score: number }[];
  remaining_requests: number | null;
}

/** Espèce choisie ou écrite par l'utilisateur. */
export interface SpeciesCorrection {
  name: string;
  latin_name: string | null;
}

export const listObservations = (projectId: string, signal?: AbortSignal) =>
  request<Observation[]>(`/projects/${projectId}/observations`, { signal });

/** L'identifiant vient du téléphone : renvoyer le même relevé ne le duplique pas. */
export function sendObservation(
  projectId: string,
  observationId: string,
  observation: ObservationInput,
  photos: Blob[],
  audio: Blob | null,
) {
  const body = new FormData();
  body.append("observation", JSON.stringify(observation));
  for (const photo of photos) body.append("photos", photo, "photo.jpg");
  if (audio) body.append("audio", audio, "memo");
  return request<Observation>(`/projects/${projectId}/observations/${observationId}`, {
    method: "PUT",
    body,
    // Un envoi figé par un réseau mourant est abandonné, puis retenté.
    signal: AbortSignal.timeout(120_000),
  });
}

const observationPath = ({ project_id, observation_id }: Observation) =>
  `/projects/${project_id}/observations/${observation_id}`;

export const deleteObservation = (observation: Observation) =>
  request<void>(observationPath(observation), { method: "DELETE" });

export const saveAim = (observation: Observation, aim: ObservationAim) =>
  request<Observation>(`${observationPath(observation)}/aim`, json("PUT", aim));

/** Relie le relevé à des plantes du jardin, ou confirme qu'elles sont à jour. */
export const linkPlants = (observation: Observation, plantIds: string[], processed: boolean) =>
  request<Observation>(
    `${observationPath(observation)}/plants`,
    json("PUT", { plant_ids: plantIds, processed }),
  );

export const observationPhotoUrl = (observation: Observation, photo: Photo) =>
  `/api${observationPath(observation)}/photos/${photo.id}`;

/** Envoie cette image à Pl@ntNet : une demande du quota, sauf si elle est déjà identifiée. */
export const identifyPhoto = (observation: Observation, photo: Photo) =>
  request<Observation>(`${observationPath(observation)}/photos/${photo.id}/identify`, {
    method: "POST",
  });

/** Sans demande à Pl@ntNet ; `null` efface la correction. */
export const correctSpecies = (
  observation: Observation,
  photo: Photo,
  correction: SpeciesCorrection | null,
) =>
  request<Observation>(
    `${observationPath(observation)}/photos/${photo.id}/species`,
    correction ? json("PUT", correction) : { method: "DELETE" },
  );

/** La clé s'enregistre mais ne se relit pas. */
export const getPlantNet = () => request<{ configured: boolean }>("/plantnet");

export const savePlantNetKey = (key: string) =>
  request<{ configured: boolean }>("/plantnet", json("PUT", { key }));

export const observationAudioUrl = (observation: Observation) =>
  `/api${observationPath(observation)}/audio`;

export interface AssistantState {
  status: "idle" | "thinking" | "implementing" | "checking" | "deploying";
  project_id: string | null;
  messages: { role: "user" | "claude"; text: string; at: string }[];
  error: string | null;
  garden: {
    project_id: string;
    revision: number;
    changes: string[];
    /** Tous les ruisseaux du plan corrigé ; `null` si aucun ne change. */
    watercourses: Watercourse[] | null;
  } | null;
  plan_ready: boolean;
  change: { title: string; files: string; checks: Record<string, boolean> } | null;
}

export const getAssistant = () => request<AssistantState>("/assistant");

export const sendMessage = (projectId: string, text: string) =>
  request<AssistantState>("/assistant/messages", json("POST", { project_id: projectId, text }));

export type AssistantAction =
  | "reset"
  | "stop"
  | "apply"
  | "reject"
  | "implement"
  | "abandon"
  | "deploy";

const ASSISTANT_ACTIONS: Record<AssistantAction, [method: string, path: string]> = {
  reset: ["DELETE", "messages"],
  stop: ["POST", "stop"],
  apply: ["POST", "garden"],
  reject: ["DELETE", "garden"],
  implement: ["POST", "code"],
  abandon: ["DELETE", "code"],
  deploy: ["POST", "code/deploy"],
};

export function actOnAssistant(action: AssistantAction) {
  const [method, path] = ASSISTANT_ACTIONS[action];
  return request<AssistantState>(`/assistant/${path}`, { method });
}

export function dictate(audio: Blob) {
  const body = new FormData();
  body.append("audio", audio, "memo");
  return request<{ text: string }>("/assistant/dictation", { method: "POST", body });
}
