import type { Calibration, Point } from "./geometry";

export type ZoneType = "terrace" | "bed" | "lawn";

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

export function uploadPhoto(id: string, file: File): Promise<Project> {
  const body = new FormData();
  body.append("file", file);
  return request<Project>(`/projects/${id}/photo`, { method: "PUT", body });
}

export const photoUrl = (projectId: string, photo: Photo) =>
  `/api/projects/${projectId}/photo?v=${photo.id}`;
