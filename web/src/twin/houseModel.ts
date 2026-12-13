// Canonical architectural model for the 3D twin and the 2D plan. A house is data: floors, rooms with
// footprints, and openings. The renderer reads this model, so a new house is a new configuration
// rather than new rendering code. Pure functions: validated here, rendered elsewhere.
//
// Coordinate convention: metres. x runs east, z runs south, y is up. A room footprint is
// [x, z, width, depth] measured on its floor, with its north-west corner at (x, z).

export type Footprint = readonly [x: number, z: number, width: number, depth: number];

export type RoomKind = "interior" | "outdoor";

/** Floor surface of a room, used for its colour in both views. */
export type FloorFinish = "wood" | "tile" | "stone";

export interface FloorDef {
  id: string;
  /** 0 = ground floor. */
  level: number;
  /** Height of the floor surface above the ground, in metres. */
  elevation: number;
  name: string;
}

export interface RoomDef {
  id: string;
  floorId: string;
  name: string;
  kind: RoomKind;
  finish: FloorFinish;
  footprint: Footprint;
  /** Exterior sides that are a full-height glass wall (no window sill, no head). Optional. */
  glazedSides?: readonly EdgeSide[];
}

/** A staircase joins two floors. Its footprint is on the lower floor; the upper end is `landing`. */
export interface StairDef {
  id: string;
  fromFloorId: string;
  toFloorId: string;
  footprint: Footprint;
}

/** Side of a room on which a main entrance opens to the outside. */
export type EdgeSide = "north" | "south" | "west" | "east";

export interface EntranceDef {
  roomId: string;
  side: EdgeSide;
}

export interface HouseConfig {
  id: string;
  name: string;
  floors: readonly FloorDef[];
  rooms: readonly RoomDef[];
  stairs: readonly StairDef[];
  /** Main doors to the outside. Optional: a house without them has only windows on its outside walls. */
  entrances?: readonly EntranceDef[];
}

export interface ModelIssue {
  code: "duplicate_id" | "invalid_footprint" | "unknown_floor" | "unknown_room" | "room_overlap" | "floor_mismatch";
  message: string;
}

function overlaps(a: Footprint, b: Footprint): boolean {
  const [ax, az, aw, ad] = a;
  const [bx, bz, bw, bd] = b;
  return Math.min(ax + aw, bx + bw) - Math.max(ax, bx) > 0 && Math.min(az + ad, bz + bd) - Math.max(az, bz) > 0;
}

/** Every rule a house configuration must satisfy before it can be rendered. Empty means valid. */
export function validateHouse(house: HouseConfig): ModelIssue[] {
  const issues: ModelIssue[] = [];
  const seen = new Set<string>();
  const claim = (id: string, label: string) => {
    if (seen.has(id)) issues.push({ code: "duplicate_id", message: `${label} "${id}" is used more than once` });
    seen.add(id);
  };

  const floorById = new Map<string, FloorDef>();
  for (const floor of house.floors) {
    claim(floor.id, "floor");
    floorById.set(floor.id, floor);
  }

  for (const room of house.rooms) {
    claim(room.id, "room");
    const [, , w, d] = room.footprint;
    if (!(w > 0 && d > 0) || room.footprint.some((value) => !Number.isFinite(value))) {
      issues.push({ code: "invalid_footprint", message: `room "${room.id}" has an empty or non-finite footprint` });
    }
    if (!floorById.has(room.floorId)) {
      issues.push({ code: "unknown_floor", message: `room "${room.id}" refers to unknown floor "${room.floorId}"` });
    }
  }

  for (const stair of house.stairs) {
    claim(stair.id, "stair");
    for (const floorId of [stair.fromFloorId, stair.toFloorId]) {
      if (!floorById.has(floorId)) {
        issues.push({ code: "unknown_floor", message: `stair "${stair.id}" refers to unknown floor "${floorId}"` });
      }
    }
  }

  // Interior rooms on the same floor must not overlap. Outdoor spaces (balcony, garden) may touch.
  const interior = house.rooms.filter((room) => room.kind === "interior");
  for (let i = 0; i < interior.length; i += 1) {
    for (let j = i + 1; j < interior.length; j += 1) {
      const a = interior[i];
      const b = interior[j];
      if (a && b && a.floorId === b.floorId && overlaps(a.footprint, b.footprint)) {
        issues.push({ code: "room_overlap", message: `rooms "${a.id}" and "${b.id}" overlap on the same floor` });
      }
    }
  }

  for (const entrance of house.entrances ?? []) {
    if (!house.rooms.some((room) => room.id === entrance.roomId)) {
      issues.push({ code: "unknown_room", message: `entrance refers to unknown room "${entrance.roomId}"` });
    }
  }

  // A stair must link two different floors, and the floors must be consecutive levels.
  for (const stair of house.stairs) {
    const from = floorById.get(stair.fromFloorId);
    const to = floorById.get(stair.toFloorId);
    if (from && to && Math.abs(from.level - to.level) !== 1) {
      issues.push({ code: "floor_mismatch", message: `stair "${stair.id}" must join consecutive floors` });
    }
  }

  return issues;
}

export function roomsOnFloor(house: HouseConfig, floorId: string): RoomDef[] {
  return house.rooms.filter((room) => room.floorId === floorId);
}

/**
 * Height of the floor that holds a room, from the canonical floor metadata. Device and attachment heights are stored
 * relative to that floor, so a scene adds this value to them. An unknown room has no floor, so the result is 0.
 */
export function floorElevationOfRoom(house: HouseConfig, roomId: string): number {
  const room = house.rooms.find((candidate) => candidate.id === roomId);
  if (room === undefined) return 0;
  return house.floors.find((floor) => floor.id === room.floorId)?.elevation ?? 0;
}

/**
 * Living Home: the V6.1 two-story demonstration house. It is a separate configuration, so the legacy
 * one-floor demo house (demo_home.py) is untouched. Its devices are not defined here: device
 * placement needs backend device identifiers, which is a separate step.
 */
export const LIVING_HOME: HouseConfig = {
  id: "living-home",
  name: "Nhà Living (giả lập)",
  floors: [
    { id: "living-ground", level: 0, elevation: 0, name: "Tầng trệt" },
    { id: "living-upper", level: 1, elevation: 3.2, name: "Tầng lầu" },
  ],
  rooms: [
    { id: "lh-foyer", floorId: "living-ground", name: "Sảnh vào", kind: "interior", finish: "tile", footprint: [0, 0, 3, 3] },
    { id: "lh-living", floorId: "living-ground", name: "Phòng khách", kind: "interior", finish: "wood", footprint: [3, 0, 5, 5], glazedSides: ["north"] },
    { id: "lh-kitchen", floorId: "living-ground", name: "Bếp", kind: "interior", finish: "tile", footprint: [8, 0, 4, 4] },
    { id: "lh-dining", floorId: "living-ground", name: "Phòng ăn", kind: "interior", finish: "wood", footprint: [0, 3, 3, 4] },
    { id: "lh-guest", floorId: "living-ground", name: "Phòng ngủ khách", kind: "interior", finish: "wood", footprint: [8, 4, 4, 4] },
    { id: "lh-wc-ground", floorId: "living-ground", name: "WC tầng trệt", kind: "interior", finish: "tile", footprint: [3, 5, 2, 3] },
    { id: "lh-garden", floorId: "living-ground", name: "Sân vườn", kind: "outdoor", finish: "stone", footprint: [0, 8, 12, 3] },
    { id: "lh-master", floorId: "living-upper", name: "Phòng ngủ chính", kind: "interior", finish: "wood", footprint: [0, 0, 6, 5] },
    { id: "lh-bedroom-2", floorId: "living-upper", name: "Phòng ngủ thứ hai", kind: "interior", finish: "wood", footprint: [6, 0, 4, 5] },
    { id: "lh-wc-upper", floorId: "living-upper", name: "WC tầng lầu", kind: "interior", finish: "tile", footprint: [0, 5, 3, 3] },
    { id: "lh-hall", floorId: "living-upper", name: "Hành lang", kind: "interior", finish: "wood", footprint: [3, 5, 2, 3] },
    { id: "lh-study", floorId: "living-upper", name: "Phòng làm việc", kind: "interior", finish: "wood", footprint: [8, 5, 4, 4] },
    { id: "lh-balcony", floorId: "living-upper", name: "Ban công", kind: "outdoor", finish: "stone", footprint: [0, 8, 8, 2] },
  ],
  entrances: [{ roomId: "lh-foyer", side: "west" }],
  stairs: [{ id: "lh-stair", fromFloorId: "living-ground", toFloorId: "living-upper", footprint: [5, 5, 3, 3] }],
};
