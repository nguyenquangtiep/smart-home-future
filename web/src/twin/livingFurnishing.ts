// The whole house's furniture as one list, and the functions both renderers use to read it. The 3D scene draws
// each floor's primitives at that floor's elevation; the 2D plan draws the same floor items as outlines. Neither
// renderer keeps its own furniture data.

import type { HouseConfig } from "./houseModel";
import { LIVING_ROOM_ITEMS, type FurnitureItem } from "./livingFurniture";
import { INTERIOR_ITEMS } from "./livingInterior";
import type { Primitive } from "./livingPrimitives";

/** Every furniture item of the Living House, in drawing order. */
export const HOUSE_FURNITURE: readonly FurnitureItem[] = [...LIVING_ROOM_ITEMS, ...INTERIOR_ITEMS];

/**
 * The floor an item stands on. A stair item (the handrail) belongs to the stair's lower floor. Returns null for an
 * unknown room, which the layout validator reports separately.
 */
export function furnitureFloorId(house: HouseConfig, item: FurnitureItem): string | null {
  const room = house.rooms.find((r) => r.id === item.roomId);
  if (room !== undefined) return room.floorId;
  const stair = house.stairs.find((s) => s.id === item.roomId);
  return stair?.fromFloorId ?? null;
}

/** The items that stand on one of the given floors, and that the plan or scene shows (not wall or ceiling fixtures). */
export function itemsOnFloors(house: HouseConfig, floorIds: readonly string[], items: readonly FurnitureItem[] = HOUSE_FURNITURE): FurnitureItem[] {
  return items.filter((item) => {
    const floorId = furnitureFloorId(house, item);
    return floorId !== null && floorIds.includes(floorId);
  });
}

/** Height of a floor surface above the ground, from the house model. Zero for an unknown floor. */
export function floorElevation(house: HouseConfig, floorId: string): number {
  return house.floors.find((floor) => floor.id === floorId)?.elevation ?? 0;
}

/** A primitive moved to its floor's height, for the 3D scene. The original stays unchanged. */
export function atFloorLevel(primitive: Primitive, elevation: number): Primitive {
  if (elevation === 0) return primitive;
  return { ...primitive, at: [primitive.at[0], primitive.at[1] + elevation, primitive.at[2]] };
}

/** Every primitive of the given floors, each moved to its floor's height. The 3D scene draws this list. */
export function floorPrimitives(house: HouseConfig, floorIds: readonly string[], items: readonly FurnitureItem[] = HOUSE_FURNITURE): Primitive[] {
  return itemsOnFloors(house, floorIds, items).flatMap((item) => {
    const elevation = floorElevation(house, furnitureFloorId(house, item) ?? "");
    return item.primitives.map((primitive) => atFloorLevel(primitive, elevation));
  });
}

/** One outline on the 2D plan: a rectangle or an ellipse, in plan metres (x right, z down). */
export type PlanShape =
  | { kind: "rect"; id: string; color: string; x: number; z: number; w: number; d: number }
  | { kind: "ellipse"; id: string; color: string; x: number; z: number; rx: number; rz: number };

/**
 * The plan outline of one primitive, or null when it is not seen from above (a leaf, a curtain panel). Rotation is
 * not drawn: no item in the house is rotated, and the outline of an axis-aligned piece is exact.
 */
export function primitivePlanShape(primitive: Primitive): PlanShape | null {
  const { id, color, at } = primitive;
  switch (primitive.shape) {
    case "box":
      return { kind: "rect", id, color, x: at[0] - primitive.size[0] / 2, z: at[2] - primitive.size[2] / 2, w: primitive.size[0], d: primitive.size[2] };
    case "soft":
      return {
        kind: "rect",
        id,
        color,
        x: at[0] - primitive.halfSize[0],
        z: at[2] - primitive.halfSize[2],
        w: primitive.halfSize[0] * 2,
        d: primitive.halfSize[2] * 2,
      };
    case "cylinder": {
      const r = Math.max(primitive.radius, primitive.topRadius ?? 0);
      return { kind: "ellipse", id, color, x: at[0], z: at[2], rx: r * primitive.scale[0], rz: r * primitive.scale[1] };
    }
    case "sphere":
    case "curtain":
      return null;
  }
}

/** Plan outlines of the floor items on one floor, drawn in list order so later items sit on top. */
export function furniturePlanShapes(house: HouseConfig, floorId: string, items: readonly FurnitureItem[] = HOUSE_FURNITURE): PlanShape[] {
  return itemsOnFloors(house, [floorId], items)
    .filter((item) => item.placement === "floor" || item.placement === "flat")
    .flatMap((item) => item.primitives.map(primitivePlanShape))
    .filter((shape): shape is PlanShape => shape !== null);
}
