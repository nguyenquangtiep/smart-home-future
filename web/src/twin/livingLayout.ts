// Placement rules for the Living House furniture. Pure functions, so the rules are tested without WebGL and
// the 2D plan and the 3D scene read the same footprints. The rules are deliberately few and simple:
//   - a floor item lies inside its room, inset from the walls;
//   - two floor items on the same floor do not overlap;
//   - no floor item covers a door's clear zone (the space a door leaf needs to open);
//   - no floor item reaches into a stairwell;
//   - a door's clear zone does not lie inside a stairwell (a door into a void is a model defect).
// They do not model full walking paths; the door and stairwell rules are the circulation checks in use.

import type { FurnitureItem } from "./livingFurniture";
import type { HouseConfig, RoomDef } from "./houseModel";
import { wallPieces } from "./livingGeometry";
import { WALL_THICKNESS } from "./layout";
import type { Primitive } from "./livingPrimitives";

/** Plan rectangle in metres: [x, z] is the north-west corner, [w, d] the size. */
export interface Rect {
  x: number;
  z: number;
  w: number;
  d: number;
}

/** How far a door's clear zone reaches into the room it opens to, in metres. */
export const DOOR_CLEARANCE = 0.8;
/** The clear zone is widened by this much on each side of the door leaf. */
const DOOR_MARGIN = 0.1;
/** Outdoor spaces are inset less than rooms: their edges are railings or house walls. */
const OUTDOOR_INSET = 0.1;
const EPS = 0.005;

export type LayoutIssueCode =
  | "unknown_room"
  | "duplicate_id"
  | "outside_room"
  | "overlap"
  | "blocks_door"
  | "in_stair_well"
  | "door_into_void";

export interface LayoutIssue {
  code: LayoutIssueCode;
  /** The furniture item, door or stairwell the issue is about. */
  subject: string;
  message: string;
}

interface Extent {
  x0: number;
  x1: number;
  z0: number;
  z1: number;
}

/** Plan extent of one primitive, with rotation applied to boxes and blocks. */
function primitiveExtent(primitive: Primitive): Extent {
  const [px, , pz] = primitive.at;
  const rotation = primitive.rotationY ?? 0;
  const cos = Math.abs(Math.cos(rotation));
  const sin = Math.abs(Math.sin(rotation));
  let hx: number;
  let hz: number;
  switch (primitive.shape) {
    case "box":
      hx = (primitive.size[0] / 2) * cos + (primitive.size[2] / 2) * sin;
      hz = (primitive.size[0] / 2) * sin + (primitive.size[2] / 2) * cos;
      break;
    case "soft":
      hx = primitive.halfSize[0] * cos + primitive.halfSize[2] * sin;
      hz = primitive.halfSize[0] * sin + primitive.halfSize[2] * cos;
      break;
    case "cylinder": {
      const r = Math.max(primitive.radius, primitive.topRadius ?? 0);
      hx = r * primitive.scale[0];
      hz = r * primitive.scale[1];
      break;
    }
    case "sphere":
      hx = primitive.radius * (primitive.squash?.[0] ?? 1);
      hz = primitive.radius * (primitive.squash?.[2] ?? 1);
      break;
    case "curtain":
      hx = primitive.width / 2;
      hz = 0.02;
      break;
  }
  return { x0: px - hx, x1: px + hx, z0: pz - hz, z1: pz + hz };
}

/** Plan footprint of a floor item, or null for items that do not stand on the floor. */
export function itemFootprint(item: FurnitureItem): Rect | null {
  if (item.placement !== "floor") return null;
  if (item.footprint !== undefined) {
    const [x, z, w, d] = item.footprint;
    return { x, z, w, d };
  }
  if (item.primitives.length === 0) return null;
  const extents = item.primitives.map(primitiveExtent);
  const x0 = Math.min(...extents.map((e) => e.x0));
  const x1 = Math.max(...extents.map((e) => e.x1));
  const z0 = Math.min(...extents.map((e) => e.z0));
  const z1 = Math.max(...extents.map((e) => e.z1));
  return { x: x0, z: z0, w: x1 - x0, d: z1 - z0 };
}

export function rectsOverlap(a: Rect, b: Rect): boolean {
  return a.x < b.x + b.w - EPS && b.x < a.x + a.w - EPS && a.z < b.z + b.d - EPS && b.z < a.z + a.d - EPS;
}

function insideRect(inner: Rect, outer: Rect): boolean {
  return inner.x >= outer.x - EPS && inner.z >= outer.z - EPS && inner.x + inner.w <= outer.x + outer.w + EPS && inner.z + inner.d <= outer.z + outer.d + EPS;
}

/**
 * Clear zones of every door on the house, both sides of each door leaf. Each zone is tagged with its floor, so
 * the rules can compare it with the stairwells on that floor.
 */
export function doorZones(house: HouseConfig): { floorId: string; subject: string; zone: Rect; swing: Rect }[] {
  const zones: { floorId: string; subject: string; zone: Rect; swing: Rect }[] = [];
  for (const floor of house.floors) {
    for (const piece of wallPieces(house, floor.id)) {
      if (piece.kind !== "door") continue;
      const subject = `door ${piece.roomId ?? "?"} ${piece.along}=${piece.line} ${piece.from.toFixed(2)}-${piece.to.toFixed(2)}`;
      const along = { from: piece.from - DOOR_MARGIN, to: piece.to + DOOR_MARGIN };
      for (const side of [-1, 1] as const) {
        const near = side === 1 ? piece.line : piece.line - DOOR_CLEARANCE;
        const zone: Rect =
          piece.along === "x"
            ? { x: along.from, z: near, w: along.to - along.from, d: DOOR_CLEARANCE }
            : { x: near, z: along.from, w: DOOR_CLEARANCE, d: along.to - along.from };
        const swing: Rect =
          piece.along === "x"
            ? { x: piece.from, z: near, w: piece.to - piece.from, d: DOOR_CLEARANCE }
            : { x: near, z: piece.from, w: DOOR_CLEARANCE, d: piece.to - piece.from };
        zones.push({ floorId: floor.id, subject, zone, swing });
      }
    }
  }
  return zones;
}

function insetFor(room: RoomDef): number {
  return room.kind === "outdoor" ? OUTDOOR_INSET : WALL_THICKNESS;
}

/** Every layout issue in the furniture list. An empty list means the placement is valid. */
export function validateInteriorLayout(house: HouseConfig, items: readonly FurnitureItem[]): LayoutIssue[] {
  const issues: LayoutIssue[] = [];
  const roomById = new Map(house.rooms.map((room) => [room.id, room]));
  const stairIds = new Set(house.stairs.map((stair) => stair.id));

  const itemIds = new Set<string>();
  const primitiveIds = new Set<string>();
  for (const item of items) {
    if (itemIds.has(item.id)) issues.push({ code: "duplicate_id", subject: item.id, message: `item id "${item.id}" is used twice` });
    itemIds.add(item.id);
    for (const primitive of item.primitives) {
      if (primitiveIds.has(primitive.id)) {
        issues.push({ code: "duplicate_id", subject: primitive.id, message: `primitive id "${primitive.id}" is used twice` });
      }
      primitiveIds.add(primitive.id);
    }
  }

  const zones = doorZones(house);
  const floorItems: { item: FurnitureItem; floorId: string; rect: Rect }[] = [];
  for (const item of items) {
    const room = roomById.get(item.roomId);
    if (room === undefined && !stairIds.has(item.roomId)) {
      issues.push({ code: "unknown_room", subject: item.id, message: `item "${item.id}" refers to unknown room "${item.roomId}"` });
      continue;
    }
    const rect = itemFootprint(item);
    if (rect === null || room === undefined) continue;
    const inset = insetFor(room);
    const [rx, rz, rw, rd] = room.footprint;
    const allowed: Rect = { x: rx + inset, z: rz + inset, w: rw - 2 * inset, d: rd - 2 * inset };
    if (!insideRect(rect, allowed)) {
      issues.push({ code: "outside_room", subject: item.id, message: `item "${item.id}" reaches outside room "${room.id}"` });
    }
    floorItems.push({ item, floorId: room.floorId, rect });
  }

  for (let i = 0; i < floorItems.length; i += 1) {
    for (let j = i + 1; j < floorItems.length; j += 1) {
      const a = floorItems[i]!;
      const b = floorItems[j]!;
      if (a.floorId === b.floorId && rectsOverlap(a.rect, b.rect)) {
        issues.push({ code: "overlap", subject: a.item.id, message: `items "${a.item.id}" and "${b.item.id}" overlap` });
      }
    }
  }

  for (const { item, floorId, rect } of floorItems) {
    for (const zone of zones) {
      if (zone.floorId === floorId && rectsOverlap(rect, zone.zone)) {
        issues.push({ code: "blocks_door", subject: item.id, message: `item "${item.id}" blocks the clear zone of ${zone.subject}` });
      }
    }
    for (const stair of house.stairs) {
      const stairRect: Rect = { x: stair.footprint[0], z: stair.footprint[1], w: stair.footprint[2], d: stair.footprint[3] };
      if (rectsOverlap(rect, stairRect)) {
        issues.push({ code: "in_stair_well", subject: item.id, message: `item "${item.id}" reaches into stairwell "${stair.id}"` });
      }
    }
  }

  // The door leaf and its swing are checked without the margin: the margin only keeps furniture off the door.
  const reportedDoors = new Set<string>();
  for (const zone of zones) {
    for (const stair of house.stairs) {
      if (stair.fromFloorId !== zone.floorId && stair.toFloorId !== zone.floorId) continue;
      const stairRect: Rect = { x: stair.footprint[0], z: stair.footprint[1], w: stair.footprint[2], d: stair.footprint[3] };
      if (rectsOverlap(zone.swing, stairRect) && !reportedDoors.has(zone.subject)) {
        reportedDoors.add(zone.subject);
        issues.push({ code: "door_into_void", subject: zone.subject, message: `${zone.subject} opens into stairwell "${stair.id}"` });
      }
    }
  }

  return issues;
}
