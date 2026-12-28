import { Box3, type Mesh, type Object3D, type PerspectiveCamera, Vector3 } from "three";
import type { Render } from "./api";
import { contains, distance, type Point } from "./geometry";

/** Hauteur des yeux du promeneur. */
const EYE_M = 1.6;

/** Allure de marche, indépendante de la vitesse de la croissance. */
const PACE_M_S = 1.5;

/** Le regard s'arrête juste avant la verticale. */
const MAX_PITCH = 1.45;

/** Cases du sol, par côté, pour trouver vite le triangle sous les pieds. */
const CELLS = 64;

/** Hauteur du sol et surface qui l'affiche ; rien hors de ses limites. */
export type GroundAt = (x: number, z: number) => { height: number; surface: Mesh } | undefined;

/** Cherche le sol affiché en un point. */
export function findGround(ground: Object3D[]): GroundAt {
  const box = new Box3();
  for (const surface of ground) box.expandByObject(surface);
  const width = Math.max(box.max.x - box.min.x, 1e-6) / CELLS;
  const depth = Math.max(box.max.z - box.min.z, 1e-6) / CELLS;
  const column = (x: number) => Math.min(CELLS - 1, Math.max(0, Math.floor((x - box.min.x) / width)));
  const row = (z: number) => Math.min(CELLS - 1, Math.max(0, Math.floor((z - box.min.z) / depth)));
  // Chaque triangle, en neuf nombres, et les triangles qui touchent chaque case.
  const triangles: number[] = [];
  const owners: Mesh[] = [];
  const cells: number[][] = Array.from({ length: CELLS * CELLS }, () => []);
  const corner = new Vector3();
  for (const surface of ground as Mesh[]) {
    const { index, attributes } = surface.geometry;
    const position = attributes.position!;
    const count = index?.count ?? position.count;
    for (let first = 0; first + 2 < count; first += 3) {
      const start = triangles.length;
      owners.push(surface);
      for (let n = first; n < first + 3; n++) {
        corner.fromBufferAttribute(position, index ? index.getX(n) : n);
        corner.applyMatrix4(surface.matrixWorld);
        triangles.push(corner.x, corner.y, corner.z);
      }
      const xs = [triangles[start]!, triangles[start + 3]!, triangles[start + 6]!];
      const zs = [triangles[start + 2]!, triangles[start + 5]!, triangles[start + 8]!];
      const right = column(Math.max(...xs));
      const bottom = row(Math.max(...zs));
      for (let j = row(Math.min(...zs)); j <= bottom; j++) {
        for (let i = column(Math.min(...xs)); i <= right; i++) cells[j * CELLS + i]!.push(start);
      }
    }
  }
  return (x, z) => {
    if (x < box.min.x || x > box.max.x || z < box.min.z || z > box.max.z) return;
    let found: ReturnType<GroundAt>;
    for (const start of cells[row(z) * CELLS + column(x)]!) {
      const [ax, ay, az, bx, by, bz, cx, cy, cz] = triangles.slice(start, start + 9) as [
        number, number, number, number, number, number, number, number, number,
      ];
      const area = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz);
      if (area === 0) continue;
      const a = ((bz - cz) * (x - cx) + (cx - bx) * (z - cz)) / area;
      const b = ((cz - az) * (x - cx) + (ax - cx) * (z - cz)) / area;
      const c = 1 - a - b;
      // Marge minime : on ne bute pas sur la limite entre deux triangles.
      if (Math.min(a, b, c) < -1e-4) continue;
      const height = a * ay + b * by + c * cy;
      if (!found || height > found.height) found = { height, surface: owners[start / 9]! };
    }
    return found;
  };
}

/** Départ : au plus près du centre de la parcelle, hors de l'eau et si possible des plantes. */
function startingPoint({ parcel, plants }: Render["spec"], groundAt: GroundAt): Point | undefined {
  const xs = parcel.boundary.map(([x]) => x);
  const ys = parcel.boundary.map(([, y]) => y);
  const [left, right, low, high] = [
    Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys),
  ];
  const center: Point = [(left + right) / 2, (low + high) / 2];
  const ponds = parcel.zones.filter(({ type }) => type === "pond");
  const steps = 40;
  let best: Point | undefined;
  let least = Infinity;
  for (let i = 0; i <= steps; i++) {
    for (let j = 0; j <= steps; j++) {
      const point: Point = [left + ((right - left) * i) / steps, low + ((high - low) * j) / steps];
      if (!contains(parcel.boundary, point) || !groundAt(point[0], -point[1])) continue;
      if (ponds.some(({ polygon }) => contains(polygon, point))) continue;
      const hidden = plants.some(
        (plant) => distance(plant.position_m, point) < plant.crown_diameter_m / 2 + 1,
      );
      const cost = distance(center, point) + (hidden ? 1e6 : 0);
      if (cost < least) [best, least] = [point, cost];
    }
  }
  return best;
}

export interface Walker {
  /** Manette, de -1 à 1 : `right` vers la droite, `ahead` vers l'avant. */
  push: (right: number, ahead: number) => void;
  /** Avance d'une image ; vrai si la vue a changé. */
  step: (seconds: number) => boolean;
  stop: () => void;
}

/** Touches de marche, par leur place : ZQSD sur un clavier français, WASD ailleurs. */
const KEYS: Record<string, [number, number]> = {
  ArrowUp: [0, 1],
  ArrowDown: [0, -1],
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  KeyW: [0, 1],
  KeyS: [0, -1],
  KeyA: [-1, 0],
  KeyD: [1, 0],
};

/** Place la caméra dans le jardin et la fait marcher ; rien si aucun sol ne convient. */
export function startWalk(
  camera: PerspectiveCamera,
  canvas: HTMLCanvasElement,
  spec: Render["spec"],
  groundAt: GroundAt,
): Walker | undefined {
  const start = startingPoint(spec, groundAt);
  if (!start) return;
  let x = start[0];
  let z = -start[1];
  // Premier regard vers la plus grande plante.
  const tallest = spec.plants.toSorted((a, b) => b.height_m - a.height_m)[0];
  let yaw = tallest ? Math.atan2(x - tallest.position_m[0], z + tallest.position_m[1]) : 0;
  let pitch = 0;
  let changed = true;
  let stick: [number, number] = [0, 0];
  const pressed = new Set<string>();
  let looking: { id: number; x: number; y: number } | undefined;

  const abort = new AbortController();
  const { signal } = abort;
  canvas.addEventListener(
    "pointerdown",
    (event) => {
      if (looking) return;
      looking = { id: event.pointerId, x: event.clientX, y: event.clientY };
      canvas.setPointerCapture(event.pointerId);
    },
    { signal },
  );
  canvas.addEventListener(
    "pointermove",
    (event) => {
      if (looking?.id !== event.pointerId) return;
      // Glisser sur toute la hauteur tourne d'un demi-tour.
      const turn = Math.PI / canvas.clientHeight;
      yaw -= (event.clientX - looking.x) * turn;
      pitch -= (event.clientY - looking.y) * turn;
      pitch = Math.min(MAX_PITCH, Math.max(-MAX_PITCH, pitch));
      looking = { id: event.pointerId, x: event.clientX, y: event.clientY };
      changed = true;
    },
    { signal },
  );
  const release = (event: PointerEvent) => {
    if (looking?.id === event.pointerId) looking = undefined;
  };
  canvas.addEventListener("pointerup", release, { signal });
  canvas.addEventListener("pointercancel", release, { signal });
  window.addEventListener(
    "keydown",
    (event) => {
      if (!KEYS[event.code] || event.ctrlKey || event.metaKey || event.altKey) return;
      // Un curseur ou une liste garde ses flèches.
      if ((event.target as Element).closest?.("input, select")) return;
      event.preventDefault();
      pressed.add(event.code);
    },
    { signal },
  );
  window.addEventListener("keyup", (event) => pressed.delete(event.code), { signal });
  // Une touche relâchée dans une autre fenêtre n'est jamais annoncée.
  window.addEventListener("blur", () => pressed.clear(), { signal });

  return {
    push: (right, ahead) => {
      stick = [right, ahead];
    },
    step: (seconds) => {
      let [right, ahead] = stick;
      for (const code of pressed) {
        right += KEYS[code]![0];
        ahead += KEYS[code]![1];
      }
      const length = Math.hypot(right, ahead);
      if (length > 0) {
        const stride = (PACE_M_S * seconds) / Math.max(1, length);
        const dx = (right * Math.cos(yaw) - ahead * Math.sin(yaw)) * stride;
        const dz = (-right * Math.sin(yaw) - ahead * Math.cos(yaw)) * stride;
        // Au bord du terrain, on longe la limite au lieu de s'arrêter net.
        const next = [[x + dx, z + dz], [x + dx, z], [x, z + dz]].find(
          ([nextX, nextZ]) => groundAt(nextX!, nextZ!),
        );
        if (next) {
          [x, z] = next as [number, number];
          changed = true;
        }
      }
      if (!changed) return false;
      changed = false;
      camera.position.set(x, (groundAt(x, z)?.height ?? 0) + EYE_M, z);
      camera.rotation.set(pitch, yaw, 0, "YXZ");
      return true;
    },
    stop: () => abort.abort(),
  };
}
