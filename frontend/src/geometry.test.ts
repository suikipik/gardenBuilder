import { describe, expect, it } from "vitest";
import {
  area,
  bottomLeft,
  centroid,
  gridStep,
  metersPerPixel,
  pathLength,
  sunDirection,
  toMeters,
  toPixels,
  type Calibration,
  type Point,
} from "./geometry";

const calibration: Calibration = {
  point_a_px: [80, 540],
  point_b_px: [720, 540],
  distance_m: 8,
  origin_px: [80, 540],
};

describe("conversion pixels/mètres", () => {
  it("déduit l'échelle de la distance connue, même en diagonale", () => {
    expect(metersPerPixel(calibration)).toBe(0.0125);
    expect(
      metersPerPixel({ ...calibration, point_a_px: [0, 0], point_b_px: [30, 40], distance_m: 5 }),
    ).toBe(0.1);
  });

  it("oriente l'axe y vers le haut", () => {
    expect(toMeters([80, 540], calibration)).toEqual([0, 0]);
    expect(toMeters([720, 60], calibration)).toEqual([8, 6]);
  });

  it("est stable après un aller-retour", () => {
    const meters = toMeters([333.33, 217.77], calibration);
    expect(toMeters(toPixels(meters, calibration), calibration)).toEqual(meters);
  });
});

describe("mesures", () => {
  const square: Point[] = [[0, 0], [8, 0], [8, 6], [0, 6]];

  it("calcule la surface quel que soit le sens du tracé", () => {
    expect(area(square)).toBe(48);
    expect(area([...square].reverse())).toBe(48);
  });

  it("additionne les segments d'une ligne", () => {
    expect(pathLength([[0, 0], [3, 4], [3, 10]])).toBe(11);
    expect(pathLength([[1, 1]])).toBe(0);
  });

  it("trouve le centre quel que soit le sens du tracé", () => {
    expect(centroid(square)).toEqual([4, 3]);
    expect(centroid([...square].reverse())).toEqual([4, 3]);
  });

  it("place l'origine en bas à gauche de la photo", () => {
    expect(bottomLeft([[80, 60], [720, 540], [90, 500]])).toEqual([80, 540]);
  });

  it.each([[8, 1], [12, 1], [13, 2], [60, 5], [100, 10], [0.6, 0.05]])(
    "choisit un pas de grille lisible pour %s m",
    (extent, step) => expect(gridStep(extent)).toBeCloseTo(step),
  );
});

it("oriente le soleil dans le repère 3D", () => {
  const rounded = (...angles: [number, number, number]) =>
    sunDirection(...angles).map((value) => Math.round(value * 1000) / 1000 + 0);
  expect(rounded(180, 0, 0)).toEqual([0, 0, 1]); // au sud : vers le bas du plan
  expect(rounded(90, 0, 0)).toEqual([1, 0, 0]); // à l'est : vers la droite
  expect(rounded(0, 0, 90)).toEqual([1, 0, 0]); // nord à droite de la photo
  expect(rounded(180, 90, 0)).toEqual([0, 1, 0]);
});
