import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { paletteColors } from "./livingPalette";
import { LIVING_ROOM_FURNITURE, type Primitive } from "./livingFurniture";
import { WALL_HEIGHT } from "./livingGeometry";

const room = LIVING_HOME.rooms.find((r) => r.id === "lh-living")!;
const [rx, rz, rw, rd] = room.footprint;

const byId = (id: string): Primitive => {
  const found = LIVING_ROOM_FURNITURE.find((p) => p.id === id);
  if (found === undefined) throw new Error(`missing primitive ${id}`);
  return found;
};

/** Half-extents of a primitive in plan (x, z) and height range. */
function extent(p: Primitive) {
  const half: readonly [number, number] = p.shape === "box" ? [p.size[0] / 2, p.size[2] / 2] : [p.radius, p.radius];
  const height = p.shape === "box" ? p.size[1] : p.shape === "cylinder" ? p.height : p.radius * 2;
  const [hx, hz] = half;
  return { x0: p.at[0] - hx, x1: p.at[0] + hx, z0: p.at[2] - hz, z1: p.at[2] + hz, y0: p.at[1] - height / 2, y1: p.at[1] + height / 2 };
}

describe("living room furniture", () => {
  it("only places pieces in the living room", () => {
    for (const p of LIVING_ROOM_FURNITURE) expect(p.roomId).toBe("lh-living");
  });

  it("keeps every piece inside the room footprint and below the wall height", () => {
    for (const p of LIVING_ROOM_FURNITURE) {
      const e = extent(p);
      expect(e.x0).toBeGreaterThanOrEqual(rx - 1e-6);
      expect(e.x1).toBeLessThanOrEqual(rx + rw + 1e-6);
      expect(e.z0).toBeGreaterThanOrEqual(rz - 1e-6);
      expect(e.z1).toBeLessThanOrEqual(rz + rd + 1e-6);
      expect(e.y1).toBeLessThanOrEqual(WALL_HEIGHT + 1e-6);
      expect(e.y0).toBeGreaterThanOrEqual(-1e-6);
    }
  });

  it("builds the sofa as an L: a main run with a chaise at the south end", () => {
    const main = byId("sofa-base");
    const chaise = byId("sofa-chaise-base");
    expect(main.at[2]).toBeLessThan(chaise.at[2]);
    expect(chaise.at[2]).toBeGreaterThan(3.4);
  });

  it("keeps the coffee table clear of the sofa", () => {
    const table = extent(byId("table-top"));
    const sofaEdge = extent(byId("sofa-base")).x1;
    expect(table.x0).toBeGreaterThan(sofaEdge);
  });

  it("uses only palette colours, with plant green only on the plant", () => {
    const palette = new Set([...paletteColors(), "#717C64"]);
    for (const p of LIVING_ROOM_FURNITURE) {
      expect(palette.has(p.color)).toBe(true);
      if (p.id.startsWith("plant-leaf")) expect(p.color).toBe("#717C64");
    }
  });

  it("has curtains that reach from the floor close to the ceiling", () => {
    const folds = LIVING_ROOM_FURNITURE.filter((p) => p.id.startsWith("curtain-") && p.id.includes("fold"));
    expect(folds.length).toBe(8);
    for (const fold of folds) {
      const e = extent(fold);
      expect(e.y1 - e.y0).toBeGreaterThan(WALL_HEIGHT - 0.1);
    }
  });

  it("gives every primitive a unique id", () => {
    const ids = LIVING_ROOM_FURNITURE.map((p) => p.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
