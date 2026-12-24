import { expect, it } from "vitest";
import { letter } from "./labels";

it("donne une lettre distincte à chaque zone", () => {
  expect([0, 1, 25, 26, 27, 52].map(letter)).toEqual(["A", "B", "Z", "AA", "AB", "BA"]);
});
