import { describe, expect, it } from "vitest";
import { ApiError } from "./api";
import { fitWithin, MAX_POSITION_AGE_MS, toPosition } from "./capture";
import { flushQueue, type QueuedObservation } from "./outbox";

const item = (id: string, minute: number): QueuedObservation => ({
  id,
  projectId: "p",
  photos: [],
  audio: null,
  note: "",
  observation: {
    schema_version: "1.0",
    captured_at: `2026-12-27T10:0${minute}:00.000Z`,
    note: id,
    position: null,
  },
});

function fakeQueue(failures: Record<string, Error> = {}) {
  const items = new Map([item("b", 2), item("a", 1), item("c", 3)].map((i) => [i.id, i]));
  const sent: string[] = [];
  return {
    items,
    sent,
    list: async () => [...items.values()],
    send: async ({ id }: QueuedObservation) => {
      if (failures[id]) throw failures[id];
      sent.push(id);
    },
    remove: async (id: string) => items.delete(id),
    update: async (changed: QueuedObservation) => items.set(changed.id, changed),
  };
}

describe("file d'attente", () => {
  it("envoie dans l'ordre du terrain et se vide", async () => {
    const queue = fakeQueue();
    expect(await flushQueue(queue)).toBe(3);
    expect(queue.sent).toEqual(["a", "b", "c"]);
    expect(queue.items.size).toBe(0);
  });

  it.each([new Error("coupure"), new ApiError("relais", 502), new ApiError("compte", 403)])(
    "garde tout quand le Mac est injoignable (%s)",
    async (failure) => {
      const queue = fakeQueue({ b: failure });
      await expect(flushQueue(queue)).rejects.toBe(failure);
      expect([...queue.items.keys()].sort()).toEqual(["b", "c"]);
      expect(queue.items.get("b")!.error).toBeUndefined();
    },
  );

  it("garde un relevé refusé, avec sa raison, sans bloquer les suivants", async () => {
    const queue = fakeQueue({ a: new ApiError("Photo illisible.", 422) });
    expect(await flushQueue(queue)).toBe(2);
    expect([...queue.items.values()]).toMatchObject([{ id: "a", error: "Photo illisible." }]);
  });
});

describe("capteurs", () => {
  const fix = { timestamp: 1000, coords: { latitude: 46.5, longitude: 3, accuracy: 4 } };

  it("ignore une position trop ancienne", () => {
    expect(toPosition(fix, 1000 + MAX_POSITION_AGE_MS)).toMatchObject({ accuracy_m: 4 });
    expect(toPosition(fix, 1001 + MAX_POSITION_AGE_MS)).toBeNull();
    expect(toPosition(null, 0)).toBeNull();
  });

  it("réduit une grande photo sans agrandir une petite", () => {
    expect(fitWithin(4000, 3000)).toEqual({ width: 2560, height: 1920 });
    expect(fitWithin(800, 600)).toEqual({ width: 800, height: 600 });
  });
});
