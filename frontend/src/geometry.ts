/** Conversion entre pixels de la photo (y vers le bas) et mètres de la parcelle (y vers le haut). */

export type Point = [number, number];

export interface Calibration {
  point_a_px: Point;
  point_b_px: Point;
  distance_m: number;
  /** Pixel de la photo qui correspond au point (0, 0) de la parcelle. */
  origin_px: Point;
}

type Scale = Pick<Calibration, "point_a_px" | "point_b_px" | "distance_m">;

export function distance(a: Point, b: Point): number {
  return Math.hypot(b[0] - a[0], b[1] - a[1]);
}

export function metersPerPixel({ point_a_px: a, point_b_px: b, distance_m }: Scale): number {
  return distance_m / distance(a, b);
}

/** Précision de 0,1 mm : évite de propager le bruit des flottants dans les données. */
const round = (value: number) => Math.round(value * 1e4) / 1e4 + 0;

export function toMeters([x, y]: Point, calibration: Calibration): Point {
  const scale = metersPerPixel(calibration);
  const [ox, oy] = calibration.origin_px;
  return [round((x - ox) * scale), round((oy - y) * scale)];
}

export function toPixels([x, y]: Point, calibration: Calibration): Point {
  const scale = metersPerPixel(calibration);
  const [ox, oy] = calibration.origin_px;
  return [ox + x / scale, oy - y / scale];
}

/** Coin inférieur gauche du rectangle englobant, en pixels. */
export function bottomLeft(points: Point[]): Point {
  return [Math.min(...points.map(([x]) => x)), Math.max(...points.map(([, y]) => y))];
}

export function area(points: Point[]): number {
  let sum = 0;
  points.forEach(([x, y], i) => {
    const [nextX, nextY] = points[(i + 1) % points.length]!;
    sum += x * nextY - nextX * y;
  });
  return Math.abs(sum) / 2;
}

/** Vrai si le point est dans le polygone. */
export function contains(polygon: Point[], [x, y]: Point): boolean {
  let inside = false;
  polygon.forEach(([ax, ay], i) => {
    const [bx, by] = polygon[(i + 1) % polygon.length]!;
    if (ay > y !== by > y && x < ax + ((y - ay) / (by - ay)) * (bx - ax)) inside = !inside;
  });
  return inside;
}

/** Centre de gravité d'un polygone, pour y poser une étiquette. */
export function centroid(points: Point[]): Point {
  let sum = 0;
  let cx = 0;
  let cy = 0;
  points.forEach(([x, y], i) => {
    const [nextX, nextY] = points[(i + 1) % points.length]!;
    const cross = x * nextY - nextX * y;
    sum += cross;
    cx += (x + nextX) * cross;
    cy += (y + nextY) * cross;
  });
  return sum === 0 ? points[0]! : [cx / (3 * sum), cy / (3 * sum)];
}

/** Vrai si deux côtés non voisins du polygone, ou de la ligne ouverte, se coupent. */
export function selfIntersects(points: Point[], closed = true): boolean {
  const n = points.length;
  const sides = closed ? n : n - 1;
  const side = (a: Point, b: Point, c: Point) =>
    Math.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]));
  for (let i = 0; i < sides; i++) {
    for (let j = i + 2; j < sides; j++) {
      if ((j + 1) % n === i) continue;
      const [a, b] = [points[i]!, points[i + 1]!];
      const [c, d] = [points[j]!, points[(j + 1) % n]!];
      if (side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0) return true;
    }
  }
  return false;
}

export function pathLength(points: Point[]): number {
  return points.slice(1).reduce((sum, point, i) => sum + distance(points[i]!, point), 0);
}

/** Ligne parallèle, à gauche dans le sens du tracé ; à droite si `offset` est négatif. */
export function offsetPath(points: Point[], offset: number): Point[] {
  const line = points.filter((point, i) => i === 0 || distance(points[i - 1]!, point) > 0);
  if (line.length < 2) return [];
  const normals = line.slice(1).map((b, i): Point => {
    const a = line[i]!;
    const length = distance(a, b);
    return [(a[1] - b[1]) / length, (b[0] - a[0]) / length];
  });
  return line.map(([x, y], i) => {
    const before = normals[i - 1] ?? normals[i]!;
    const after = normals[i] ?? before;
    // Dans un virage, garde l'écart avec les deux côtés ; un angle très aigu ne fait pas de pointe.
    const divisor = Math.max(1 + before[0] * after[0] + before[1] * after[1], 0.5);
    return [
      round(x + (offset * (before[0] + after[0])) / divisor),
      round(y + (offset * (before[1] + after[1])) / divisor),
    ];
  });
}

/** Repères répartis le long d'une ligne, avec leur direction en degrés (sens trigonométrique). */
export function marksAlong(points: Point[], spacing: number): { at: Point; angleDeg: number }[] {
  const total = pathLength(points);
  const count = Math.max(1, Math.floor(total / spacing));
  const marks: { at: Point; angleDeg: number }[] = [];
  let start = 0;
  points.slice(1).forEach((b, i) => {
    const a = points[i]!;
    const length = distance(a, b);
    const angleDeg = (Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI;
    while (length > 0 && marks.length < count) {
      const t = ((total * (marks.length + 0.5)) / count - start) / length;
      if (t > 1) break;
      marks.push({ at: [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])], angleDeg });
    }
    start += length;
  });
  return marks;
}

/**
 * Direction du soleil dans le repère 3D (x à droite, y en haut, -z vers le haut du plan).
 * L'azimut est horaire depuis le nord, lui-même horaire depuis le haut du plan.
 */
export function sunDirection(
  azimuthDeg: number,
  elevationDeg: number,
  northAngleDeg: number,
): [number, number, number] {
  const angle = ((northAngleDeg + azimuthDeg) * Math.PI) / 180;
  const elevation = (elevationDeg * Math.PI) / 180;
  const flat = Math.cos(elevation);
  return [flat * Math.sin(angle), Math.sin(elevation), -flat * Math.cos(angle)];
}

/** Point visé sur le plan, avec un azimut horaire depuis le nord, comme pour le soleil. */
export function aimAt(
  [x, y]: Point,
  azimuthDeg: number,
  distanceM: number,
  northAngleDeg: number,
): Point {
  const angle = ((northAngleDeg + azimuthDeg) * Math.PI) / 180;
  return [x + distanceM * Math.sin(angle), y + distanceM * Math.cos(angle)];
}

/** Degré entier dans [0, 360[. */
export const wholeDegrees = (angle: number) => ((Math.round(angle) % 360) + 360) % 360;

/** Pas de grille « rond » (1, 2 ou 5 × 10ⁿ) donnant au plus `maxLines` intervalles. */
export function gridStep(extent: number, maxLines = 12): number {
  const raw = extent / maxLines;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((n) => n * magnitude).find((step) => step >= raw * 0.999)!;
}
