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

export type PlantKind = "tree" | "shrub" | "groundcover";

export interface Species {
  id: string;
  name: string;
  latin_name: string | null;
  kind: PlantKind;
  default_height_m: number;
  default_crown_diameter_m: number;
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
  path: Point[];
  width_m: number;
}

export interface Zone {
  id: string;
  type: ZoneType;
  polygon: Point[];
}

export interface ParcelInput {
  schema_version: "1.0";
  units: "m";
  north_angle_deg: number;
  boundary: Point[];
  zones: Zone[];
  watercourses: Watercourse[];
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

export interface Project extends ProjectSummary {
  photo: Photo | null;
  plan: { calibration: Calibration; parcel: ParcelInput & { parcel_id: string } } | null;
  inventory: InventoryInput;
}

function errorMessage(detail: unknown, status: number): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && typeof detail[0]?.msg === "string") {
    return detail[0].msg.replace(/^Value error, /, "");
  }
  return `L'API a répondu avec une erreur (HTTP ${status}).`;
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
    throw new Error(errorMessage(body?.detail, response.status));
  }
  return (await response.json()) as T;
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export const listProjects = (signal?: AbortSignal) =>
  request<ProjectSummary[]>("/projects", { signal });

export const getProject = (id: string, signal?: AbortSignal) =>
  request<Project>(`/projects/${encodeURIComponent(id)}`, { signal });

export const createProject = (name: string) =>
  request<Project>("/projects", json("POST", { name }));

export const savePlan = (id: string, plan: PlanInput) =>
  request<Project>(`/projects/${id}/plan`, json("PUT", plan));

export const saveInventory = (id: string, inventory: InventoryInput) =>
  request<Project>(`/projects/${id}/inventory`, json("PUT", inventory));

export const listSpecies = (signal?: AbortSignal) => request<Species[]>("/species", { signal });

export function uploadPhoto(id: string, file: File): Promise<Project> {
  const body = new FormData();
  body.append("file", file);
  return request<Project>(`/projects/${id}/photo`, { method: "PUT", body });
}

export const photoUrl = (projectId: string, photo: Photo) =>
  `/api/projects/${projectId}/photo?v=${photo.id}`;
