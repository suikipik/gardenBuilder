import { expect, it } from "vitest";
import { describeAlert, letter } from "./labels";

it("donne une lettre distincte à chaque zone", () => {
  expect([0, 1, 25, 26, 27, 52].map(letter)).toEqual(["A", "B", "Z", "AA", "AB", "BA"]);
});

it("explique une alerte avec le nom des plantes et une distance", () => {
  const alert = {
    code: "CROWN_OVERLAP",
    severity: "warning",
    plant_ids: ["a", "b"],
    distance_m: 1.25,
  } as const;
  const names: Record<string, string> = { a: "1. Chêne", b: "2. Genêt" };
  expect(describeAlert({ ...alert, plant_ids: [...alert.plant_ids] }, (id) => names[id]!)).toBe(
    "1. Chêne et 2. Genêt : les couronnes se recouvrent sur 1,3 m.",
  );
  expect(
    describeAlert({ ...alert, plant_ids: ["a", "b"], distance_m: 0.02 }, (id) => names[id]!),
  ).toContain("sur moins de 0,1 m.");
});
