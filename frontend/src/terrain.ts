import type { Terrain } from "./api";
import type { Point } from "./geometry";

export interface Contour {
  height_m: number;
  /** Segments indépendants, en mètres dans le repère de la parcelle. */
  segments: [Point, Point][];
}

export function heightRange({ heights_m }: Terrain): number {
  return heights_m.reduce((max, row) => Math.max(max, ...row), 0);
}

/** Écart entre deux courbes : 0,5 m, ou plus si le dénivelé est grand. */
export function contourStep(terrain: Terrain): number {
  const range = heightRange(terrain);
  return [0.5, 1, 2, 5, 10, 20, 50].find((step) => range / step <= 25) ?? 100;
}

/** Courbes de niveau, par interpolation dans deux triangles par maille. */
export function contours(terrain: Terrain, step = contourStep(terrain)): Contour[] {
  const { origin_m, spacing_m, heights_m } = terrain;
  const byLevel = new Map<number, [Point, Point][]>();
  const node = (row: number, column: number) => ({
    x: origin_m[0] + column * spacing_m,
    y: origin_m[1] + row * spacing_m,
    h: heights_m[row]![column]!,
  });
  type Node = ReturnType<typeof node>;

  function cut(corners: Node[]) {
    const heights = corners.map(({ h }) => h);
    const last = Math.floor(Math.max(...heights) / step);
    // Un sommet pile à la hauteur de la courbe compte comme étant au-dessus.
    for (let level = Math.floor(Math.min(...heights) / step) + 1; level <= last; level++) {
      const height = level * step;
      const ends: Point[] = [];
      corners.forEach((a, i) => {
        const b = corners[(i + 1) % 3]!;
        if (a.h < height === b.h < height) return;
        const share = (height - a.h) / (b.h - a.h);
        ends.push([a.x + share * (b.x - a.x), a.y + share * (b.y - a.y)]);
      });
      if (ends.length !== 2) continue;
      if (!byLevel.has(level)) byLevel.set(level, []);
      byLevel.get(level)!.push([ends[0]!, ends[1]!]);
    }
  }

  for (let row = 0; row + 1 < heights_m.length; row++) {
    for (let column = 0; column + 1 < heights_m[row]!.length; column++) {
      const a = node(row, column);
      const c = node(row + 1, column + 1);
      cut([a, node(row, column + 1), c]);
      cut([a, c, node(row + 1, column)]);
    }
  }
  return [...byLevel]
    .sort(([a], [b]) => a - b)
    .map(([level, segments]) => ({ height_m: level * step, segments }));
}

/** Vrai si un point sort du relief, qui ne couvre que la parcelle et ses abords à l'import. */
export function exceedsTerrain(points: Point[], { origin_m, spacing_m, heights_m }: Terrain) {
  const width = (heights_m[0]!.length - 1) * spacing_m;
  const height = (heights_m.length - 1) * spacing_m;
  return points.some(
    ([x, y]) =>
      x < origin_m[0] || y < origin_m[1] || x > origin_m[0] + width || y > origin_m[1] + height,
  );
}

export interface GpsPoint {
  name: string;
  latitude_deg: number;
  longitude_deg: number;
}

/** Lit des points collés, un par ligne : « 46.5, 3.0 nom ». Renvoie la première ligne fautive. */
export function parseGps(text: string): GpsPoint[] | { invalid: string } {
  const points: GpsPoint[] = [];
  for (const line of text.split("\n").map((value) => value.trim())) {
    if (!line) continue;
    const match = /^(-?\d+\.\d+)°?\s*[,;\s]\s*(-?\d+\.\d+)°?(?:[,;\s]+(.*))?$/.exec(line);
    const [latitude, longitude] = [Number(match?.[1]), Number(match?.[2])];
    // Décimales exigées, sinon « 46,5 3,2 » serait lu 46 et 5. Le Lambert-93 ne couvre que la
    // France métropolitaine.
    if (!match || latitude < 41 || latitude > 52 || longitude < -6 || longitude > 11) {
      return { invalid: line };
    }
    points.push({
      name: match[3]?.trim() || `Point ${points.length + 1}`,
      latitude_deg: latitude,
      longitude_deg: longitude,
    });
  }
  return points;
}
