import { describe, expect, it } from "vitest";
import type { Terrain } from "./api";
import { contours, contourStep, exceedsTerrain, parseGps } from "./terrain";

const terrain = (heights_m: number[][]): Terrain => ({
  origin_m: [-2, 10],
  spacing_m: 2,
  heights_m,
  source: "Relief fictif",
  imported_on: "2026-01-01",
  fit_error_m: 0,
});

describe("courbes de niveau", () => {
  it("place les courbes d'une pente régulière", () => {
    // Un mètre de plus tous les 2 m vers la droite.
    const lines = contours(terrain([[0, 1, 2], [0, 1, 2], [0, 1, 2]]), 0.5);
    expect(lines.map(({ height_m }) => height_m)).toEqual([0.5, 1, 1.5, 2]);
    for (const { height_m, segments } of lines) {
      for (const [x] of segments.flat()) expect(x).toBeCloseTo(-2 + 2 * height_m);
      const length = segments.reduce((sum, [a, b]) => sum + Math.abs(a[1] - b[1]), 0);
      expect(length).toBeCloseTo(4);
    }
  });

  it("ferme la courbe autour d'une butte", () => {
    const [line] = contours(terrain([[0, 0, 0], [0, 0.8, 0], [0, 0, 0]]), 0.5);
    const ends = new Map<string, number>();
    for (const point of line!.segments.flat()) {
      const key = point.map((value) => value.toFixed(6)).join();
      ends.set(key, (ends.get(key) ?? 0) + 1);
    }
    expect(new Set(ends.values())).toEqual(new Set([2]));
  });

  it("n'en trace aucune sur un sol plat", () => {
    expect(contours(terrain([[1, 1], [1, 1]]))).toEqual([]);
  });

  it("espace les courbes d'un grand dénivelé", () => {
    expect(contourStep(terrain([[0, 11], [0, 11]]))).toBe(0.5);
    expect(contourStep(terrain([[0, 20], [0, 20]]))).toBe(1);
    expect(contourStep(terrain([[0, 200], [0, 200]]))).toBe(10);
  });
});

it("signale un contour qui sort du relief", () => {
  const square = terrain([[0, 0], [0, 0]]);
  expect(exceedsTerrain([[-2, 10], [0, 12]], square)).toBe(false);
  expect(exceedsTerrain([[1, 11]], square)).toBe(true);
});

describe("points GPS collés", () => {
  it("lit latitude, longitude et nom", () => {
    expect(parseGps("46.5, 3.001  portail nord\n\n 46.6;-1.25\n47.0 2.0")).toEqual([
      { name: "portail nord", latitude_deg: 46.5, longitude_deg: 3.001 },
      { name: "Point 2", latitude_deg: 46.6, longitude_deg: -1.25 },
      { name: "Point 3", latitude_deg: 47, longitude_deg: 2 },
    ]);
    expect(parseGps(" \n")).toEqual([]);
  });

  it.each(["portail", "46.5", "3.0, 46.5", "46,5 3,2"])("refuse « %s »", (line) => {
    expect(parseGps(`46.5, 3.0\n${line}`)).toEqual({ invalid: line });
  });
});
