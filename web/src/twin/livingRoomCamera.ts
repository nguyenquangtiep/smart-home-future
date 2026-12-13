// Eye-level camera for an interior room. The camera stands in a corner of the room, a little inside the walls,
// at standing eye height, and looks at the room centre. It picks a corner that no furniture covers, so the view
// never starts inside a piece. Pure function: tested without WebGL.

import type { HouseConfig } from "./houseModel";
import type { FurnitureItem } from "./livingFurniture";
import { furnitureFloorId, floorElevation } from "./livingFurnishing";
import { itemFootprint, type Rect } from "./livingLayout";
import { WALL_THICKNESS } from "./layout";
import { wallPieces } from "./livingGeometry";
import type { Vec3 } from "./livingPrimitives";

/** Standing eye height of a person above the floor surface, in metres. */
export const ROOM_EYE_HEIGHT = 1.5;
/** The camera looks at the middle of the room, at a height about the seated eye level. */
export const ROOM_TARGET_HEIGHT = 1.0;
/** A room is small: a wide but not distorting field of view. */
export const ROOM_FOV_DEGREES = 62;
/** The camera keeps this distance from the walls, so it does not stand against a wall face. */
export const ROOM_CAMERA_INSET = 0.45;
/** No furniture may be this close to the camera position. */
const CLEARANCE = 0.2;

export interface RoomPose {
  position: Vec3;
  target: Vec3;
  fov: number;
  near: number;
  far: number;
}

/** Lexicographic comparison: the first score decides, the second breaks ties. */
function isBetter(a: [number, number], b: [number, number]): boolean {
  return a[0] !== b[0] ? a[0] > b[0] : a[1] > b[1];
}

function clearOf(rects: readonly Rect[], x: number, z: number): boolean {
  return rects.every((r) => x < r.x - CLEARANCE || x > r.x + r.w + CLEARANCE || z < r.z - CLEARANCE || z > r.z + r.d + CLEARANCE);
}

/**
 * Distance from a point to the nearest door of the room, or Infinity when the room has no door. A camera far from
 * the doors stands with its back to the wall that carries them, so the wall does not fill the view.
 */
function distanceToNearestDoor(house: HouseConfig, roomId: string, point: [number, number]): number {
  const room = house.rooms.find((r) => r.id === roomId);
  if (room === undefined) return Infinity;
  return wallPieces(house, room.floorId)
    .filter((piece) => piece.roomId === roomId && piece.kind === "door")
    .map((piece) => {
      const mid = (piece.from + piece.to) / 2;
      const [dx, dz] = piece.along === "x" ? [mid, piece.line] : [piece.line, mid];
      return Math.hypot(point[0] - dx, point[1] - dz);
    })
    .reduce((best, d) => Math.min(best, d), Infinity);
}

/**
 * The eye-level pose for an interior room, or null when the room is outdoor, unknown, or when every corner is
 * covered by furniture. Among the corners clear of furniture, the camera takes the one farthest from the room's
 * doors, and breaks ties by the distance from the room centre, so it sees the whole room rather than its door wall.
 */
/** Height of the window view's target: the middle of the glass, so the curtains above and the sill below are both in frame. */
const WINDOW_TARGET_HEIGHT = 1.4;

/**
 * Eye-level pose that looks at the first glass wall of a room, from the far side of the room. It shows the window, its
 * curtains and the furniture in front of them. Null when the room has no glass, or when the far side is blocked by
 * furniture; the caller then falls back to the room corner view.
 */
export function roomWindowPose(house: HouseConfig, roomId: string, items: readonly FurnitureItem[]): RoomPose | null {
  const room = house.rooms.find((r) => r.id === roomId);
  if (room === undefined || room.kind !== "interior") return null;
  const glass = wallPieces(house, room.floorId).find((piece) => piece.roomId === roomId && piece.kind === "glass");
  if (glass === undefined) return null;
  const [x, z, w, d] = room.footprint;
  const inset = WALL_THICKNESS + ROOM_CAMERA_INSET;
  const windowCentre = (glass.from + glass.to) / 2;
  const alongX = glass.along === "x";
  // The camera stands on the side opposite the glass, at the window's centre line along the wall.
  const towardRoomCentre = alongX ? glass.line < z + d / 2 : glass.line < x + w / 2;
  const cameraX = alongX ? windowCentre : towardRoomCentre ? x + w - inset : x + inset;
  const cameraZ = alongX ? (towardRoomCentre ? z + d - inset : z + inset) : windowCentre;
  const rects = items
    .filter((item) => item.roomId === roomId && furnitureFloorId(house, item) === room.floorId)
    .map(itemFootprint)
    .filter((rect): rect is Rect => rect !== null);
  if (!clearOf(rects, cameraX, cameraZ)) return null;
  const elevation = floorElevation(house, room.floorId);
  const target: Vec3 = alongX ? [windowCentre, elevation + WINDOW_TARGET_HEIGHT, glass.line] : [glass.line, elevation + WINDOW_TARGET_HEIGHT, windowCentre];
  return {
    position: [cameraX, elevation + ROOM_EYE_HEIGHT, cameraZ],
    target,
    fov: ROOM_FOV_DEGREES,
    near: 0.05,
    far: 40,
  };
}

/** A room whose shorter side is at most this is narrow: its inspection view is aimed through an open side, if it has one. */
export const NARROW_ROOM_SIDE = 2.5;
/** How far beyond an open side the narrow-room view reaches, in metres: enough to show the opening and what lies past it. */
export const OPENING_REACH = 2.5;

type Side = "north" | "south" | "west" | "east";

/**
 * Sides of a room that have no wall of the room itself. Such a side is an opening, to a stair well, a landing or
 * another space. A wall counts when it runs along the side and covers its midpoint; walls of other rooms do not count.
 */
function openSides(house: HouseConfig, roomId: string): Side[] {
  const room = house.rooms.find((r) => r.id === roomId);
  if (room === undefined) return [];
  const [x, z, w, d] = room.footprint;
  const pieces = wallPieces(house, room.floorId).filter((piece) => piece.roomId === roomId);
  const sides: [Side, "x" | "z", number, number, number][] = [
    ["west", "z", x, z + d / 2, z + d / 2],
    ["east", "z", x + w, z + d / 2, z + d / 2],
    ["north", "x", z, x + w / 2, x + w / 2],
    ["south", "x", z + d, x + w / 2, x + w / 2],
  ];
  return sides
    .filter(([, along, line, mid]) => !pieces.some((piece) => piece.along === along && Math.abs(piece.line - line) < 0.3 && piece.from <= mid && mid <= piece.to))
    .map(([side]) => side);
}

/** The narrow-room view must see at least this far through the opening, in metres, or it keeps the room-centre view. */
export const MIN_OPENING_VIEW = 2;

/**
 * Distance from a point at eye level to the first solid wall on an axis-aligned ray, or Infinity when the ray is clear.
 * Glass does not block the ray. Doors do, because they stand higher than the eye line of the camera.
 */
function distanceToFirstWall(house: HouseConfig, floorId: string, origin: [number, number], direction: Side): number {
  const alongX = direction === "east" || direction === "west";
  const sign = direction === "east" || direction === "south" ? 1 : -1;
  const [ox, oz] = origin;
  const from = alongX ? ox : oz;
  const across = alongX ? oz : ox;
  const wallDistances = wallPieces(house, floorId)
    .filter((piece) => piece.kind !== "glass" && (piece.along === "x") !== alongX)
    .filter((piece) => piece.from <= across && across <= piece.to)
    .map((piece) => (piece.line - from) * sign - WALL_THICKNESS / 2);
  // A staircase rises from its lower floor, so its footprint blocks the eye-level ray there. On its upper floor the
  // same footprint is the open landing, which the ray may cross.
  const stairDistances = house.stairs
    .filter((stair) => stair.fromFloorId === floorId)
    .map((stair) => stair.footprint)
    .filter(([x, z, w, d]) => (alongX ? z <= across && across <= z + d : x <= across && across <= x + w))
    .map(([x, z, w, d]) => {
      const entry = alongX ? (sign > 0 ? x : x + w) : sign > 0 ? z : z + d;
      return (entry - from) * sign;
    });
  return [...wallDistances, ...stairDistances]
    .filter((distance) => distance > 0)
    .reduce((nearest, distance) => Math.min(nearest, distance), Infinity);
}

/**
 * Point the narrow-room view looks at: through the single open side, as far as the geometry allows up to OPENING_REACH.
 * Returns null when the room is not narrow, does not have exactly one open side, or the clear view through the opening
 * is shorter than MIN_OPENING_VIEW. Every other room keeps its room-centre view.
 */
function openingAim(house: HouseConfig, roomId: string, camera: [number, number]): [number, number] | null {
  const room = house.rooms.find((r) => r.id === roomId);
  if (room === undefined || Math.min(room.footprint[2], room.footprint[3]) > NARROW_ROOM_SIDE) return null;
  const sides = openSides(house, roomId);
  const onlySide = sides.length === 1 ? sides[0] : undefined;
  if (onlySide === undefined) return null;
  const clear = Math.min(OPENING_REACH, distanceToFirstWall(house, room.floorId, camera, onlySide));
  if (clear < MIN_OPENING_VIEW) return null;
  const [cx, cz] = camera;
  const step: Record<Side, [number, number]> = { east: [1, 0], west: [-1, 0], south: [0, 1], north: [0, -1] };
  const [dx, dz] = step[onlySide];
  return [cx + dx * clear, cz + dz * clear];
}

export function roomInspectionPose(house: HouseConfig, roomId: string, items: readonly FurnitureItem[]): RoomPose | null {
  const room = house.rooms.find((r) => r.id === roomId);
  if (room === undefined || room.kind !== "interior") return null;
  const [x, z, w, d] = room.footprint;
  const inset = WALL_THICKNESS + ROOM_CAMERA_INSET;
  const centreX = x + w / 2;
  const centreZ = z + d / 2;
  const corners: [number, number][] = [
    [x + inset, z + inset],
    [x + w - inset, z + inset],
    [x + inset, z + d - inset],
    [x + w - inset, z + d - inset],
  ];
  const rects = items
    .filter((item) => item.roomId === roomId && furnitureFloorId(house, item) === room.floorId)
    .map(itemFootprint)
    .filter((rect): rect is Rect => rect !== null);
  const clear = corners.filter(([cx, cz]) => clearOf(rects, cx, cz));
  if (clear.length === 0) return null;
  const centreDistance = ([cx, cz]: [number, number]) => Math.hypot(cx - centreX, cz - centreZ);
  const score = (corner: [number, number]): [number, number] => [distanceToNearestDoor(house, roomId, corner), centreDistance(corner)];
  const [cx, cz] = clear.reduce((best, corner) => (isBetter(score(corner), score(best)) ? corner : best));
  const elevation = floorElevation(house, room.floorId);
  const aim = openingAim(house, roomId, [cx, cz]) ?? [centreX, centreZ];
  return {
    position: [cx, elevation + ROOM_EYE_HEIGHT, cz],
    target: [aim[0], elevation + ROOM_TARGET_HEIGHT, aim[1]],
    fov: ROOM_FOV_DEGREES,
    near: 0.05,
    far: 40,
  };
}

/** Distances from the device to the camera, tried in this order. The first one that is clear of furniture wins. */
const FOCUS_DISTANCES: readonly number[] = [2.0, 1.6, 2.5, 3.0];

/**
 * Eye-level pose that looks at one device in an interior room. The camera stands in the room, on the line that runs
 * from the nearest wall through the device, so the device sits on the wall it is mounted on and the room around it
 * stays in view. The wall, the room and the floor come from the canonical house model; no per-device view is written
 * by hand. Null when the device is outside the room or every candidate distance is covered by furniture.
 */
export function deviceFocusPose(house: HouseConfig, roomId: string, device: Vec3, items: readonly FurnitureItem[]): RoomPose | null {
  const room = house.rooms.find((r) => r.id === roomId);
  if (room === undefined || room.kind !== "interior") return null;
  const [x, z, w, d] = room.footprint;
  const [dx, dy, dz] = device;
  const inside = dx >= x && dx <= x + w && dz >= z && dz <= z + d;
  if (!inside) return null;
  const inset = WALL_THICKNESS + ROOM_CAMERA_INSET;
  // Distance to each wall, and the inward unit direction of that wall.
  const walls: readonly { gap: number; inward: readonly [number, number] }[] = [
    { gap: dx - x, inward: [1, 0] },
    { gap: x + w - dx, inward: [-1, 0] },
    { gap: dz - z, inward: [0, 1] },
    { gap: z + d - dz, inward: [0, -1] },
  ];
  const nearest = walls.reduce((best, wall) => (wall.gap < best.gap ? wall : best));
  const rects = items
    .filter((item) => item.roomId === roomId && furnitureFloorId(house, item) === room.floorId)
    .map(itemFootprint)
    .filter((rect): rect is Rect => rect !== null);
  const elevation = floorElevation(house, room.floorId);
  for (const distance of FOCUS_DISTANCES) {
    const cameraX = clamp(dx + nearest.inward[0] * distance, x + inset, x + w - inset);
    const cameraZ = clamp(dz + nearest.inward[1] * distance, z + inset, z + d - inset);
    if (clearOf(rects, cameraX, cameraZ)) {
      return {
        position: [cameraX, elevation + ROOM_EYE_HEIGHT, cameraZ],
        target: [dx, dy, dz],
        fov: ROOM_FOV_DEGREES,
        near: 0.05,
        far: 40,
      };
    }
  }
  return null;
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(Math.max(value, low), high);
}

