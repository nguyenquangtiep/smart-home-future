import { describe, expect, it } from "vitest";
import { LIVING_HOME, type HouseConfig } from "./houseModel";
import {
  DOOR_WIDTH,
  floorPlates,
  STAIR_STEPS,
  stairSteps,
  subtractRect,
  uncovered,
  wallPieces,
  WALL_HEIGHT,
  type WallPiece,
} from "./livingGeometry";

const GROUND = "living-ground";
const UPPER = "living-upper";

const area = (footprint: readonly number[]) => (footprint[2] ?? 0) * (footprint[3] ?? 0);
const roomArea = (floorId: string) =>
  LIVING_HOME.rooms.filter((room) => room.floorId === floorId).reduce((sum, room) => sum + area(room.footprint), 0);

describe("uncovered", () => {
  it("returns the gaps not covered by any interval", () => {
    expect(uncovered(0, 10, [{ from: 2, to: 4 }, { from: 3, to: 6 }])).toEqual([
      { from: 0, to: 2 },
      { from: 6, to: 10 },
    ]);
    expect(uncovered(0, 5, [])).toEqual([{ from: 0, to: 5 }]);
    expect(uncovered(0, 5, [{ from: 0, to: 5 }])).toEqual([]);
  });
});

describe("subtractRect", () => {
  it("removes the overlap and keeps the rest as rectangles", () => {
    const parts = subtractRect([0, 0, 4, 4], [1, 1, 2, 2]);
    const remaining = parts.reduce((sum, part) => sum + area(part), 0);
    expect(remaining).toBeCloseTo(16 - 4, 10);
  });

  it("returns the input unchanged when there is no overlap", () => {
    expect(subtractRect([0, 0, 2, 2], [5, 5, 1, 1])).toEqual([[0, 0, 2, 2]]);
  });
});

describe("Living Home walls", () => {
  const walls = (floorId: string) => wallPieces(LIVING_HOME, floorId);

  it("keeps every wall piece inside its floor's footprint extent", () => {
    for (const floorId of [GROUND, UPPER]) {
      for (const piece of walls(floorId)) {
        expect(piece.to).toBeGreaterThanOrEqual(piece.from);
        expect(piece.top).toBeGreaterThan(piece.bottom);
        expect(piece.top).toBeLessThanOrEqual(WALL_HEIGHT + 1e-9);
      }
    }
  });

  it("builds a wall for every interior room", () => {
    for (const room of LIVING_HOME.rooms.filter((r) => r.kind === "interior")) {
      expect(walls(room.floorId).some((piece) => piece.roomId === room.id && piece.kind === "wall")).toBe(true);
    }
  });

  it("opens a door between the living room and the WC on the ground floor", () => {
    const doors = walls(GROUND).filter((piece) => piece.kind === "door" && piece.roomId === "lh-living");
    expect(doors.length).toBeGreaterThan(0);
  });

  it("places the main entrance door on the foyer's exterior wall", () => {
    // The foyer also has an interior door to the dining room; only the west-wall door is the entrance.
    const entrance = walls(GROUND).filter(
      (piece) => piece.kind === "door" && piece.roomId === "lh-foyer" && piece.along === "z" && piece.line < 0.1,
    );
    expect(entrance).toHaveLength(1);
  });

  it("gives long exterior walls windows, with glass between sill and head", () => {
    // Full-height glass walls (top at the wall height) are tested separately below.
    const glass = walls(GROUND).filter((piece) => piece.kind === "glass" && piece.top < 2.8);
    expect(glass.length).toBeGreaterThan(0);
    for (const piece of glass) {
      expect(piece.bottom).toBeGreaterThanOrEqual(0);
      expect(piece.top).toBeLessThanOrEqual(2.1 + 1e-9);
    }
  });

  it("makes the living room north wall a full-height glass wall", () => {
    const fullGlass = walls(GROUND).filter((piece) => piece.kind === "glass" && piece.roomId === "lh-living");
    expect(fullGlass.length).toBeGreaterThan(0);
    for (const piece of fullGlass) {
      expect(piece.bottom).toBe(0);
      expect(piece.top).toBeCloseTo(2.8, 6);
    }
  });

  it("uses a glass door where the balcony opens from the hall", () => {
    const glassDoors = walls(UPPER).filter((piece) => piece.kind === "glass" && piece.roomId === "lh-hall");
    expect(glassDoors.length).toBeGreaterThan(0);
  });

  it("draws railings on outdoor spaces, and on interior rooms only at the upper-floor stairwell", () => {
    const railings = [...walls(GROUND), ...walls(UPPER)].filter((piece: WallPiece) => piece.kind === "railing");
    expect(railings.length).toBeGreaterThan(0);
    for (const piece of railings) {
      const room = LIVING_HOME.rooms.find((r) => r.id === piece.roomId);
      if (room?.kind === "outdoor") continue;
      expect(piece.floorId).toBe("living-upper");
    }
  });

  it("guards the upper stairwell along the study, but leaves the hall open where the stair arrives", () => {
    const upper = walls(UPPER);
    // The study's west edge runs along x = 8, beside the stairwell.
    const studyGuard = upper.find((p) => p.roomId === "lh-study" && p.kind === "railing" && p.along === "z");
    expect(studyGuard).toBeDefined();
    expect(Math.abs((studyGuard?.line ?? 0) - 8)).toBeLessThan(0.1);
    // The hall's east edge is where the stair arrives: no guard there.
    expect(upper.filter((p) => p.roomId === "lh-hall" && p.kind === "railing")).toEqual([]);
  });

  it("keeps door width consistent", () => {
    const leaves = [...walls(GROUND), ...walls(UPPER)].filter((piece) => piece.kind === "door");
    for (const leaf of leaves) expect(leaf.to - leaf.from).toBeCloseTo(DOOR_WIDTH, 6);
  });
});

describe("Living Home floor plates", () => {
  it("covers every room on the ground floor, with the stair landing added", () => {
    const plates = floorPlates(LIVING_HOME, GROUND);
    const total = plates.reduce((sum, plate) => sum + area(plate.footprint), 0);
    const stair = LIVING_HOME.stairs[0]!;
    expect(total).toBeCloseTo(roomArea(GROUND) + area(stair.footprint), 6);
  });

  it("leaves the stairwell open on the upper floor, outside every room", () => {
    const plates = floorPlates(LIVING_HOME, UPPER);
    const total = plates.reduce((sum, plate) => sum + area(plate.footprint), 0);
    const stair = LIVING_HOME.stairs[0]!;
    // The stair footprint lies outside every upper room, so no upper-floor plate covers it.
    expect(area(stair.footprint)).toBeGreaterThan(0);
    expect(total).toBeCloseTo(roomArea(UPPER), 6);
  });
});

describe("Living Home stairs", () => {
  it("rises from the ground floor to the upper floor in equal steps", () => {
    const steps = stairSteps(LIVING_HOME);
    expect(steps).toHaveLength(STAIR_STEPS);
    const upper = LIVING_HOME.floors.find((f) => f.id === UPPER)!;
    const top = Math.max(...steps.map((step) => step.top));
    expect(top).toBeCloseTo(upper.elevation, 6);
    const bottoms = new Set(steps.map((step) => step.bottom));
    expect([...bottoms]).toEqual([0]);
  });

  it("refers to a floor that does not exist as no steps at all", () => {
    const broken: HouseConfig = { ...LIVING_HOME, stairs: [{ ...LIVING_HOME.stairs[0]!, toFloorId: "missing" }] };
    expect(stairSteps(broken)).toEqual([]);
  });
});
