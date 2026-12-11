import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { HOUSE_FURNITURE } from "./livingFurnishing";
import { itemFootprint, validateInteriorLayout, type Rect } from "./livingLayout";
import { WALL_THICKNESS } from "./layout";
import type { FurnitureItem } from "./livingFurniture";

function item(id: string): FurnitureItem {
  const found = HOUSE_FURNITURE.find((candidate) => candidate.id === id);
  if (found === undefined) throw new Error(`missing furniture item ${id}`);
  return found;
}

function roomRect(roomId: string): Rect {
  const room = LIVING_HOME.rooms.find((r) => r.id === roomId);
  if (room === undefined) throw new Error(`missing room ${roomId}`);
  const [x, z, w, d] = room.footprint;
  return { x, z, w, d };
}

function containedIn(inner: Rect, outer: Rect): boolean {
  return inner.x >= outer.x - 1e-6 && inner.z >= outer.z - 1e-6 && inner.x + inner.w <= outer.x + outer.w + 1e-6 && inner.z + inner.d <= outer.z + outer.d + 1e-6;
}

describe("Phase 3F furnishings: validation", () => {
  it("passes the layout validator for the whole house after the additions", () => {
    expect(validateInteriorLayout(LIVING_HOME, HOUSE_FURNITURE)).toEqual([]);
  });

  it("gives every furniture item and primitive a unique identifier", () => {
    const itemIds = HOUSE_FURNITURE.map((i) => i.id);
    expect(new Set(itemIds).size).toBe(itemIds.length);
    const primitiveIds = HOUSE_FURNITURE.flatMap((i) => i.primitives.map((p) => p.id));
    expect(new Set(primitiveIds).size).toBe(primitiveIds.length);
  });

  it("keeps new identifiers out of the reserved asset prefixes", () => {
    for (const i of HOUSE_FURNITURE) {
      expect(i.id.startsWith("sofa-") || i.id.startsWith("plant-"), i.id).toBe(false);
    }
  });
});

describe("entrance bench", () => {
  it("stands in the entrance hall, inside the room", () => {
    const bench = item("foyer-bench");
    expect(bench.roomId).toBe("lh-foyer");
    expect(bench.placement).toBe("floor");
    const footprint = itemFootprint(bench);
    expect(footprint).not.toBeNull();
    if (footprint !== null) expect(containedIn(footprint, roomRect("lh-foyer"))).toBe(true);
  });

  it("stays south of both door approaches", () => {
    const footprint = itemFootprint(item("foyer-bench"));
    // The west and east door clearances cover z from 0.95 to 2.05, so the bench must end before z 0.95.
    if (footprint === null) throw new Error("bench has no footprint");
    expect(footprint.z + footprint.d).toBeLessThan(0.95);
  });
});

describe("bedroom-2 shelving", () => {
  it("stands against the west wall, inside the room", () => {
    const shelf = item("bedroom2-shelving");
    expect(shelf.roomId).toBe("lh-bedroom-2");
    const footprint = itemFootprint(shelf);
    expect(footprint).not.toBeNull();
    if (footprint === null) return;
    expect(containedIn(footprint, roomRect("lh-bedroom-2"))).toBe(true);
    const innerWestFace = 6.07 + WALL_THICKNESS / 2;
    expect(footprint.x).toBeCloseTo(innerWestFace, 2);
  });

  it("sits clear of the west door approach and the wardrobe", () => {
    const footprint = itemFootprint(item("bedroom2-shelving"));
    if (footprint === null) throw new Error("shelving has no footprint");
    // The west door clearance runs along z from 1.95 to 3.05 at the wall; the wardrobe ends at z 1.6.
    expect(footprint.z).toBeGreaterThan(3.05);
  });
});
