import { describe, expect, it } from "vitest";
import { CURTAIN_HEIGHT, curtainSet, type CurtainSpec } from "./livingCurtains";
import { atFloorLevel } from "./livingFurnishing";
import { type CurtainWindow, curtainWindowsOf, DAYLIGHT_SOURCE_DISTANCE, DAYLIGHT_SOURCE_INTENSITY, daylightOpeningFor, daylightOpenings, diffuseIntensity, diffuseSourcesOf, openingIntensity } from "./livingDaylight";
import type { Footprint } from "./houseModel";
import type { Primitive } from "./livingPrimitives";

const LIVING: CurtainSpec = { roomId: "lh-living", idPrefix: "curtain", wallLine: 0.07, inward: 0.17, windowFrom: 3.25, windowTo: 7.75, height: CURTAIN_HEIGHT };
const MASTER: CurtainSpec = { roomId: "lh-master", idPrefix: "master-curtain", wallLine: 0.07, inward: 0.17, windowFrom: 2.1, windowTo: 3.9, height: CURTAIN_HEIGHT };
const GUEST: CurtainSpec = { roomId: "lh-guest", idPrefix: "guest-curtain", wallLine: 7.93, inward: -0.17, windowFrom: 9.3, windowTo: 10.7, height: CURTAIN_HEIGHT };
const BEDROOM2: CurtainSpec = { roomId: "lh-bedroom-2", idPrefix: "bedroom2-curtain", wallLine: 0.07, inward: 0.13, windowFrom: 7.1, windowTo: 8.9, height: CURTAIN_HEIGHT };

// Footprints as declared in houseModel.ts: [x, z, width, depth].
const LIVING_ROOM: Footprint = [3, 0, 5, 5];
const GUEST_ROOM: Footprint = [8, 4, 4, 4];
const MASTER_ROOM: Footprint = [0, 0, 6, 5];
const BEDROOM2_ROOM: Footprint = [6, 0, 4, 5];
const ROOMS = [
  { id: "lh-living", footprint: LIVING_ROOM },
  { id: "lh-guest", footprint: GUEST_ROOM },
  { id: "lh-master", footprint: MASTER_ROOM },
  { id: "lh-bedroom-2", footprint: BEDROOM2_ROOM },
];

const GROUND: CurtainWindow = { spec: LIVING, elevation: 0, footprint: LIVING_ROOM };
const UPPER: CurtainWindow = { spec: MASTER, elevation: 3, footprint: MASTER_ROOM };

describe("daylightOpeningFor", () => {
  it("places the living source where the approved scene put it", () => {
    const [x, y, z] = daylightOpeningFor(GROUND).position;
    expect(x).toBeCloseTo(5.5, 9);
    expect(y).toBeCloseTo(1.9, 9);
    expect(z).toBeCloseTo(-0.6, 9);
  });

  it("keeps the approved living reach so the noon scene does not change", () => {
    expect(daylightOpeningFor(GROUND).reach).toBe(DAYLIGHT_SOURCE_DISTANCE);
  });

  it("puts each source outside the glass, on the far side of the wall from its room", () => {
    // Master and second bedroom sit on the z = 0 wall (room at +z), so the source is at -z.
    expect(daylightOpeningFor({ spec: MASTER, elevation: 0, footprint: MASTER_ROOM }).position[2]).toBeCloseTo(-0.6, 9);
    expect(daylightOpeningFor({ spec: BEDROOM2, elevation: 0, footprint: BEDROOM2_ROOM }).position[2]).toBeCloseTo(-0.6, 9);
    // The guest room sits on the far wall (room at -z), so the source is at +z.
    expect(daylightOpeningFor({ spec: GUEST, elevation: 0, footprint: GUEST_ROOM }).position[2]).toBeCloseTo(8.6, 9);
  });

  it("raises the source to the floor the window is on", () => {
    expect(daylightOpeningFor(UPPER).position[1]).toBeCloseTo(4.9, 9);
    expect(daylightOpeningFor(GROUND).position[1]).toBeCloseTo(1.9, 9);
  });

  it("centres each source on its window", () => {
    expect(daylightOpeningFor(UPPER).position[0]).toBeCloseTo(3.0, 9);
    expect(daylightOpeningFor({ spec: GUEST, elevation: 0, footprint: GUEST_ROOM }).position[0]).toBeCloseTo(10.0, 9);
  });

  it("limits a bedroom source to the far corner of its own room rather than the approved living reach", () => {
    // The master source is at (3, 4.9, -0.6); the far corner of the master floor (6, 3, 5) is about 6.35 m away.
    // Walls are not modelled, so the living room below can still receive a little light: see the Phase 5C evidence.
    const reach = daylightOpeningFor(UPPER).reach;
    expect(reach).toBeLessThan(DAYLIGHT_SOURCE_DISTANCE);
    expect(reach).toBeGreaterThan(5);
  });

  it("names the two panels of its curtain set", () => {
    expect(daylightOpeningFor(UPPER).panelIds).toEqual(["master-curtain-west", "master-curtain-east"]);
  });
});

describe("curtainWindowsOf", () => {
  it("returns one window per curtain set, however many panels it has", () => {
    const primitives: Primitive[] = [...curtainSet(LIVING), ...curtainSet(MASTER), ...curtainSet(GUEST)];
    expect(curtainWindowsOf(primitives, ROOMS).map((w) => w.spec.idPrefix)).toEqual(["curtain", "master-curtain", "guest-curtain"]);
  });

  it("reads the floor elevation back from a panel placed on an upper floor", () => {
    const placed = curtainSet(MASTER).map((p) => atFloorLevel(p, 3));
    const [first] = curtainWindowsOf(placed, ROOMS);
    expect(first?.elevation).toBeCloseTo(3, 9);
  });

  it("skips a window whose room is not declared rather than guessing its footprint", () => {
    expect(curtainWindowsOf(curtainSet(MASTER), [])).toEqual([]);
  });

  it("ignores primitives that are not curtains", () => {
    expect(curtainWindowsOf([], ROOMS)).toEqual([]);
  });

  it("gives one opening for each registered window", () => {
    const windows: CurtainWindow[] = [GROUND, UPPER, { spec: GUEST, elevation: 0, footprint: GUEST_ROOM }, { spec: BEDROOM2, elevation: 3, footprint: BEDROOM2_ROOM }];
    expect(daylightOpenings(windows).map((o) => o.roomId)).toEqual(["lh-living", "lh-master", "lh-guest", "lh-bedroom-2"]);
  });
});

describe("openingIntensity", () => {
  const living = daylightOpeningFor(GROUND);
  const open = new Map([
    ["curtain-west", 0],
    ["curtain-east", 0],
  ]);
  const closed = new Map([
    ["curtain-west", 1],
    ["curtain-east", 1],
  ]);

  it("is the full approved strength when the daytime window is open", () => {
    expect(openingIntensity(living, open, 1)).toBeCloseTo(DAYLIGHT_SOURCE_INTENSITY, 9);
  });

  it("is zero when the curtain is closed", () => {
    expect(openingIntensity(living, closed, 1)).toBe(0);
  });

  it("is intermediate when the curtain is partly open", () => {
    const half = new Map([
      ["curtain-west", 0.5],
      ["curtain-east", 0.5],
    ]);
    const value = openingIntensity(living, half, 1);
    expect(value).toBeGreaterThan(0);
    expect(value).toBeLessThan(DAYLIGHT_SOURCE_INTENSITY);
  });

  it("is zero at night, whatever the curtain position, so opening curtains adds no daytime light", () => {
    expect(openingIntensity(living, open, 0)).toBe(0);
    expect(openingIntensity(living, closed, 0)).toBe(0);
  });

  it("treats a missing drawn panel as open, which keeps the approved look before the scene reports positions", () => {
    expect(openingIntensity(living, new Map(), 1)).toBeCloseTo(DAYLIGHT_SOURCE_INTENSITY, 9);
  });

  it("clamps the daylight factor so a bad value cannot brighten a window beyond its strength", () => {
    expect(openingIntensity(living, open, 3)).toBeCloseTo(DAYLIGHT_SOURCE_INTENSITY, 9);
    expect(openingIntensity(living, open, -1)).toBe(0);
    expect(openingIntensity(living, open, Number.NaN)).toBe(0);
  });

  it("keeps other openings of the house independent when one curtain closes", () => {
    const master = daylightOpeningFor(UPPER);
    const drawn = new Map([
      ["curtain-west", 1],
      ["curtain-east", 1],
      ["master-curtain-west", 0],
      ["master-curtain-east", 0],
    ]);
    expect(openingIntensity(living, drawn, 1)).toBe(0);
    expect(openingIntensity(master, drawn, 1)).toBeCloseTo(DAYLIGHT_SOURCE_INTENSITY, 9);
  });
});

describe("diffuseSourcesOf", () => {
  const windows: CurtainWindow[] = [GROUND, { spec: GUEST, elevation: 0, footprint: GUEST_ROOM }, UPPER, { spec: BEDROOM2, elevation: 3, footprint: BEDROOM2_ROOM }];

  it("gives one source per room with a window and none for a room without one", () => {
    const sources = diffuseSourcesOf(windows, ROOMS);
    expect(sources.map((s) => s.roomId)).toEqual(["lh-living", "lh-guest", "lh-master", "lh-bedroom-2"]);
    expect(diffuseSourcesOf([], ROOMS)).toEqual([]);
  });

  it("keeps the reach inside the room: half the shorter side, so no light passes a wall in plan", () => {
    const living = diffuseSourcesOf(windows, ROOMS).find((s) => s.roomId === "lh-living");
    expect(living?.reach).toBeCloseTo(2.5, 9);
    const guest = diffuseSourcesOf(windows, ROOMS).find((s) => s.roomId === "lh-guest");
    expect(guest?.reach).toBeCloseTo(2, 9);
  });

  it("is too short to reach a floor 3 m below, so an upper room does not light the room beneath", () => {
    const master = diffuseSourcesOf(windows, ROOMS).find((s) => s.roomId === "lh-master");
    // The master source is 4.5 m above the ground floor; its reach must stay below that drop.
    expect(master?.reach).toBeLessThan(4.5);
    expect(master?.position[1]).toBeCloseTo(3 + 1.5, 9);
  });

  it("scales admittance with glazed area per floor area", () => {
    const living = diffuseSourcesOf(windows, ROOMS).find((s) => s.roomId === "lh-living");
    // 4.5 m wide by the curtain height over a 5 m by 5 m floor.
    expect(living?.admittance).toBeCloseTo((4.5 * CURTAIN_HEIGHT) / 25, 9);
  });
});

describe("diffuseIntensity", () => {
  const living = diffuseSourcesOf([GROUND], ROOMS)[0];
  const open = new Map([
    ["curtain-west", 0],
    ["curtain-east", 0],
  ]);
  const closed = new Map([
    ["curtain-west", 1],
    ["curtain-east", 1],
  ]);

  it("is zero when the curtains are closed, so closed curtains take the room's diffuse daylight away", () => {
    expect(living).toBeDefined();
    if (living) expect(diffuseIntensity(living, closed, 1)).toBe(0);
  });

  it("is zero at night, whatever the curtain position", () => {
    if (living) {
      expect(diffuseIntensity(living, open, 0)).toBe(0);
      expect(diffuseIntensity(living, open, Number.NaN)).toBe(0);
    }
  });

  it("is positive and rises with openness", () => {
    const half = new Map([
      ["curtain-west", 0.5],
      ["curtain-east", 0.5],
    ]);
    if (living) {
      const full = diffuseIntensity(living, open, 1);
      const partial = diffuseIntensity(living, half, 1);
      expect(full).toBeGreaterThan(partial);
      expect(partial).toBeGreaterThan(0);
    }
  });
});
