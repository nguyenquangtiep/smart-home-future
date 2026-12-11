import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { paletteColors } from "./livingPalette";
import { LIVING_ROOM_FURNITURE, PLANT_CENTRE, type Primitive } from "./livingFurniture";
import { WALL_HEIGHT } from "./livingGeometry";

const room = LIVING_HOME.rooms.find((r) => r.id === "lh-living")!;
const [rx, rz, rw, rd] = room.footprint;

const byId = (id: string): Primitive => {
  const found = LIVING_ROOM_FURNITURE.find((p) => p.id === id);
  if (found === undefined) throw new Error(`missing primitive ${id}`);
  return found;
};

/** Plan half-extents (x, z) and vertical range of a primitive. A curtain is a flat panel in the x-y plane. */
function extent(p: Primitive) {
  const [hx, hz, height] =
    p.shape === "box" ? [p.size[0] / 2, p.size[2] / 2, p.size[1]]
    : p.shape === "curtain" ? [p.width / 2, 0.01, p.height]
    : p.shape === "soft" ? [p.halfSize[0], p.halfSize[2], p.halfSize[1] * 2]
    : p.shape === "cylinder" ? [p.radius, p.radius, p.height]
    : [p.radius, p.radius, p.radius * 2];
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

  it("has two floor-to-ceiling curtain panels on the north glass wall", () => {
    const curtains = LIVING_ROOM_FURNITURE.filter((p) => p.shape === "curtain");
    expect(curtains.map((c) => c.id)).toEqual(["curtain-west", "curtain-east"]);
    for (const curtain of curtains) {
      expect(curtain.at[1] - (curtain.shape === "curtain" ? curtain.height / 2 : 0)).toBeLessThan(0.05);
      if (curtain.shape === "curtain") expect(curtain.height).toBeGreaterThan(WALL_HEIGHT - 0.1);
      expect(curtain.at[2]).toBeLessThan(0.5);
    }
  });

  it("puts decorative pillows on the sofa, inside its footprint", () => {
    const pillows = LIVING_ROOM_FURNITURE.filter((p) => p.id.startsWith("sofa-pillow"));
    expect(pillows.length).toBe(3);
    const sofaBase = extent(byId("sofa-base"));
    for (const pillow of pillows) {
      const e = extent(pillow);
      expect(e.z0).toBeGreaterThanOrEqual(sofaBase.z0 - 1e-6);
      expect(e.z1).toBeLessThanOrEqual(sofaBase.z1 + 1e-6);
    }
  });

  it("keeps the plant leaves within reach of the stem and below the ceiling", () => {
    const leaves = LIVING_ROOM_FURNITURE.filter((p) => p.id.startsWith("plant-leaf"));
    expect(leaves.length).toBe(64);
    for (const leaf of leaves) {
      const dx = leaf.at[0] - PLANT_CENTRE.x;
      const dz = leaf.at[2] - PLANT_CENTRE.z;
      expect(Math.hypot(dx, dz)).toBeLessThanOrEqual(0.36 + 1e-6);
      expect(extent(leaf).y1).toBeLessThan(WALL_HEIGHT);
    }
  });

  it("places one glowing ceiling strip under the ceiling plane", () => {
    const glowing = LIVING_ROOM_FURNITURE.filter((p) => p.glow === true);
    expect(glowing.map((g) => g.id)).toEqual(["ceiling-strip"]);
    expect(extent(glowing[0]!).y1).toBeLessThanOrEqual(WALL_HEIGHT);
  });

  it("assigns every primitive a material role", () => {
    const roles = new Set(["fabric", "wood", "metal", "plain", "glass"]);
    for (const p of LIVING_ROOM_FURNITURE) expect(roles.has(p.material)).toBe(true);
  });

  it("gives every primitive a unique id", () => {
    const ids = LIVING_ROOM_FURNITURE.map((p) => p.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
