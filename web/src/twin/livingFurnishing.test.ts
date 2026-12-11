import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { HOUSE_FURNITURE, atFloorLevel, floorElevation, floorPrimitives, furnitureFloorId, furniturePlanShapes, itemsOnFloors, primitivePlanShape } from "./livingFurnishing";
import { GLASS_COLOR, NEUTRAL, PLANT_GREEN, WOOD_FLOOR } from "./livingPalette";
import { boxAt, cylinderAt, softAt, sphereAt } from "./livingPrimitives";

const GROUND = "living-ground";
const UPPER = "living-upper";

describe("the whole house's furniture", () => {
  it("maps every item to a floor of the house", () => {
    for (const item of HOUSE_FURNITURE) expect(furnitureFloorId(LIVING_HOME, item), item.id).not.toBeNull();
  });

  it("places furniture on both floors", () => {
    expect(itemsOnFloors(LIVING_HOME, [GROUND]).length).toBeGreaterThan(10);
    expect(itemsOnFloors(LIVING_HOME, [UPPER]).length).toBeGreaterThan(10);
  });

  it("uses only palette colours (plus the wood, glass and plant colours), and green only on plants", () => {
    const allowed = new Set<string>([...Object.values(NEUTRAL), WOOD_FLOOR, GLASS_COLOR]);
    for (const item of HOUSE_FURNITURE) {
      for (const primitive of item.primitives) {
        if (primitive.color === PLANT_GREEN) expect(primitive.id, primitive.id).toMatch(/shrub|plant-leaf/);
        else expect(allowed.has(primitive.color), `${primitive.id} ${primitive.color}`).toBe(true);
      }
    }
  });

  it("gives every primitive a material role that the renderer knows", () => {
    const roles = new Set(["fabric", "wood", "metal", "plain", "glass"]);
    for (const item of HOUSE_FURNITURE) for (const p of item.primitives) expect(roles.has(p.material), p.id).toBe(true);
  });
});

describe("floor levels", () => {
  it("raises upper-floor primitives by the upper floor's elevation", () => {
    const upperElevation = floorElevation(LIVING_HOME, UPPER);
    expect(upperElevation).toBeGreaterThan(3);
    const bed = floorPrimitives(LIVING_HOME, [UPPER]).find((p) => p.id === "master-bed-frame");
    expect(bed).toBeDefined();
    const original = HOUSE_FURNITURE.flatMap((item) => item.primitives).find((p) => p.id === "master-bed-frame");
    expect(bed?.at[1]).toBeCloseTo((original?.at[1] ?? 0) + upperElevation, 6);
  });

  it("leaves ground-floor primitives at their own height", () => {
    const sofa = floorPrimitives(LIVING_HOME, [GROUND]).find((p) => p.id === "sofa-base");
    const original = HOUSE_FURNITURE.flatMap((item) => item.primitives).find((p) => p.id === "sofa-base");
    expect(sofa?.at[1]).toBe(original?.at[1]);
  });

  it("returns nothing for a floor that is not shown", () => {
    expect(floorPrimitives(LIVING_HOME, [])).toEqual([]);
  });

  it("does not modify the primitive it lifts", () => {
    const p = boxAt("lh-master", "probe", [1, 0.5, 1], [0.2, 0.2, 0.2], NEUTRAL.graphite, "metal");
    const lifted = atFloorLevel(p, 3.2);
    expect(lifted.at[1]).toBeCloseTo(3.7, 6);
    expect(p.at[1]).toBe(0.5);
  });
});

describe("plan outlines", () => {
  it("draws boxes and blocks as rectangles and cylinders as ellipses, and skips leaves", () => {
    expect(primitivePlanShape(boxAt("r", "b", [1, 0, 2], [0.4, 0.2, 0.6], NEUTRAL.graphite, "plain"))).toMatchObject({ kind: "rect", x: 0.8, z: 1.7, w: 0.4, d: 0.6 });
    expect(primitivePlanShape(softAt("r", "s", [1, 0, 2], [1, 0.4, 2], NEUTRAL.textileGrey))).toMatchObject({ kind: "rect", w: 1, d: 2 });
    expect(primitivePlanShape(cylinderAt("r", "c", [1, 0, 2], 0.3, 0.4, NEUTRAL.graphite, "metal", { scale: [1, 0.5] }))).toMatchObject({ kind: "ellipse", rx: 0.3, rz: 0.15 });
    expect(primitivePlanShape(sphereAt("r", "l", [1, 0, 2], 0.1, PLANT_GREEN, "plain"))).toBeNull();
  });

  it("outlines the floor items of each floor and no wall or ceiling fixture", () => {
    const shapes = furniturePlanShapes(LIVING_HOME, GROUND);
    expect(shapes.length).toBeGreaterThan(40);
    const ids = shapes.map((s) => s.id);
    expect(ids).toContain("sofa-base");
    expect(ids).not.toContain("ceiling-strip");
    expect(ids).not.toContain("art-frame");
  });
});
