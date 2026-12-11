import { describe, expect, it } from "vitest";
import { LIVING_ROOM_FURNITURE, PLANT_CENTRE } from "./livingFurniture";
import { furnitureContactDecals, MAX_CONTACT_STRENGTH, wallBaseDecals } from "./livingContact";

const decals = furnitureContactDecals(LIVING_ROOM_FURNITURE);

describe("furniture contact shading", () => {
  it("adds decals under the table legs, the sofa legs and the plant pot", () => {
    const footprints = decals.map((d) => `${d.x.toFixed(2)},${d.z.toFixed(2)}`);
    expect(footprints.length).toBeGreaterThanOrEqual(12);
    expect(decals.some((d) => Math.abs(d.x - 6.2) < 0.01 && Math.abs(d.z - 2.4) < 0.01)).toBe(true);
    expect(decals.some((d) => Math.abs(d.x - PLANT_CENTRE.x) < 0.01 && Math.abs(d.z - PLANT_CENTRE.z) < 0.01)).toBe(true);
  });

  it("keeps every strength between 0 and the maximum, so no outline reads as a hard edge", () => {
    for (const decal of decals) {
      expect(decal.strength).toBeGreaterThan(0);
      expect(decal.strength).toBeLessThanOrEqual(MAX_CONTACT_STRENGTH + 1e-9);
    }
  });

  it("never shades a curtain or the rug itself", () => {
    expect(decals.some((d) => Math.abs(d.x - 3.4) < 0.01 && Math.abs(d.z - 0.24) < 0.01)).toBe(false);
    expect(decals.some((d) => Math.abs(d.x - 5.8) < 0.01 && Math.abs(d.z - 2.6) < 0.01 && d.halfX > 1.4)).toBe(false);
  });

  it("places every decal on the floor (height 0) or on the rug (rug top 0.024), offset just above it", () => {
    for (const decal of decals) {
      const surface = Math.round((decal.y - 0.002) * 1000) / 1000;
      expect([0, 0.024]).toContain(surface);
    }
  });
});

describe("wall base shading", () => {
  it("creates one strip along each of the four inner wall faces", () => {
    const strips = wallBaseDecals([3, 0, 5, 5], 0.14);
    expect(strips.length).toBe(4);
    for (const strip of strips) {
      expect(strip.x).toBeGreaterThan(3);
      expect(strip.x).toBeLessThan(8);
      expect(strip.z).toBeGreaterThan(0);
      expect(strip.z).toBeLessThan(5);
    }
  });
});
