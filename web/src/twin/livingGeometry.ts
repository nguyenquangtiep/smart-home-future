// Shared architectural geometry for the Living House. Both the 3D renderer and the 2D plan read these
// pieces, so a wall, door or window is defined once. Pure functions: tested without WebGL.
//
// Conventions: metres. A footprint is [x, z, width, depth] on its floor. "along" is the direction a
// wall runs (x or z). Heights in a WallPiece are relative to the surface of its floor.

import { WALL_THICKNESS } from "./layout";
import type { Footprint } from "./cameraViews";
import type { EdgeSide, FloorFinish, HouseConfig, RoomDef, StairDef } from "./houseModel";

export const WALL_HEIGHT = 2.8;
export const DOOR_HEIGHT = 2.1;
export const DOOR_WIDTH = 0.9;
export const GLASS_DOOR_WIDTH = 1.4;
export const WINDOW_SILL = 0.9;
export const WINDOW_HEAD = 2.1;
export const WINDOW_MAX_WIDTH = 1.8;
export const RAILING_HEIGHT = 1.0;
export const FLOOR_THICKNESS = 0.2;
export const STAIR_STEPS = 16;

/** Exterior walls shorter than this get no window. */
const MIN_WINDOW_RUN = 2.4;
/** A shared edge shorter than this cannot hold a door. */
const MIN_OPENING_RUN = 1.2;
const EPS = 1e-6;

export type Axis = "x" | "z";

export type WallKind = "wall" | "glass" | "door" | "railing";

export interface WallPiece {
  floorId: string;
  /** Room that owns the piece (the room whose edge it lies on). */
  roomId: string;
  kind: WallKind;
  along: Axis;
  /** Coordinate of the piece's centre line across its run (z for an x-running wall). */
  line: number;
  from: number;
  to: number;
  /** Height range relative to the floor surface. */
  bottom: number;
  top: number;
}

export interface FloorPlate {
  floorId: string;
  /** A room id, or a stair id for the stair landing plate. */
  id: string;
  finish: FloorFinish;
  footprint: Footprint;
}

export interface StairStep {
  stairId: string;
  footprint: Footprint;
  /** Absolute heights in metres (the lower floor's surface is 0 for the ground floor). */
  bottom: number;
  top: number;
}

interface Edge {
  side: EdgeSide;
  along: Axis;
  coord: number;
  from: number;
  to: number;
  /** +1 when the outside lies at larger coordinates, -1 otherwise. */
  outward: 1 | -1;
}

interface Interval {
  from: number;
  to: number;
}

type OpeningKind = "door" | "glass-door" | "window" | "glass-wall" | "open" | "guard";

interface Opening extends Interval {
  kind: OpeningKind;
  /** Room id on the other side of a door, or null for an exterior door. */
  neighbourId: string | null;
}

/** Start and end of a footprint along one axis. */
function startOf(footprint: Footprint, axis: Axis): number {
  return axis === "x" ? footprint[0] : footprint[1];
}

function endOf(footprint: Footprint, axis: Axis): number {
  return axis === "x" ? footprint[0] + footprint[2] : footprint[1] + footprint[3];
}

const OTHER: Record<Axis, Axis> = { x: "z", z: "x" };

export function edgesOf(footprint: Footprint): Edge[] {
  const [x, z, w, d] = footprint;
  return [
    { side: "north", along: "x", coord: z, from: x, to: x + w, outward: -1 },
    { side: "south", along: "x", coord: z + d, from: x, to: x + w, outward: 1 },
    { side: "west", along: "z", coord: x, from: z, to: z + d, outward: -1 },
    { side: "east", along: "z", coord: x + w, from: z, to: z + d, outward: 1 },
  ];
}

/** Part of `edge` that another footprint shares, when that footprint lies just outside it. */
function sharedSegment(edge: Edge, other: Footprint): Interval | null {
  const across = OTHER[edge.along];
  const touches =
    edge.outward === 1
      ? Math.abs(startOf(other, across) - edge.coord) < EPS
      : Math.abs(endOf(other, across) - edge.coord) < EPS;
  if (!touches) return null;
  const from = Math.max(edge.from, startOf(other, edge.along));
  const to = Math.min(edge.to, endOf(other, edge.along));
  return to - from > EPS ? { from, to } : null;
}

/** Parts of [from, to] that no covering interval reaches. Covering intervals may overlap. */
export function uncovered(from: number, to: number, covered: readonly Interval[]): Interval[] {
  const sorted = [...covered].sort((a, b) => a.from - b.from);
  const gaps: Interval[] = [];
  let cursor = from;
  for (const piece of sorted) {
    if (piece.from - cursor > EPS) gaps.push({ from: cursor, to: Math.min(piece.from, to) });
    cursor = Math.max(cursor, piece.to);
    if (cursor >= to) break;
  }
  if (to - cursor > EPS) gaps.push({ from: cursor, to });
  return gaps.filter((gap) => gap.to - gap.from > EPS);
}

/** Splits a rectangle around a hole, returning up to four rectangles. */
export function subtractRect(footprint: Footprint, hole: Footprint): Footprint[] {
  const [x, z, w, d] = footprint;
  const [hx, hz, hw, hd] = hole;
  const ix0 = Math.max(x, hx);
  const ix1 = Math.min(x + w, hx + hw);
  const iz0 = Math.max(z, hz);
  const iz1 = Math.min(z + d, hz + hd);
  if (ix1 - ix0 <= EPS || iz1 - iz0 <= EPS) return [footprint];
  const pieces: Footprint[] = [];
  if (iz0 - z > EPS) pieces.push([x, z, w, iz0 - z]);
  if (z + d - iz1 > EPS) pieces.push([x, iz1, w, z + d - iz1]);
  if (ix0 - x > EPS) pieces.push([x, iz0, ix0 - x, iz1 - iz0]);
  if (x + w - ix1 > EPS) pieces.push([ix1, iz0, x + w - ix1, iz1 - iz0]);
  return pieces;
}

function stairsTouchingFloor(house: HouseConfig, floorId: string): StairDef[] {
  return house.stairs.filter((stair) => stair.fromFloorId === floorId || stair.toFloorId === floorId);
}

interface Neighbour extends Interval {
  kind: "interior" | "outdoor" | "stair";
  roomId: string | null;
  stairId?: string;
}

/** Every neighbouring room or stair on the same floor that shares part of an edge. */
function neighboursOf(edge: Edge, room: RoomDef, house: HouseConfig, floorId: string): Neighbour[] {
  const found: Neighbour[] = [];
  for (const other of house.rooms) {
    if (other.id === room.id || other.floorId !== floorId) continue;
    const segment = sharedSegment(edge, other.footprint);
    if (segment !== null) found.push({ ...segment, kind: other.kind, roomId: other.id });
  }
  for (const stair of stairsTouchingFloor(house, floorId)) {
    const segment = sharedSegment(edge, stair.footprint);
    if (segment !== null) found.push({ ...segment, kind: "stair", roomId: null, stairId: stair.id });
  }
  return found;
}

/**
 * What a stair does to a room edge beside it. On the ground floor the stair is an open passage. On the upper
 * floor the stairwell is a hole, so the edge gets a guard, except where the stair arrives: the room edge at the
 * top end of the stair (the stair climbs toward smaller x, so its top end is at `footprint[0]`).
 */
function stairEdgeKind(stair: StairDef, floorId: string, edge: Edge): OpeningKind {
  if (stair.fromFloorId === floorId) return "open";
  const arrives = edge.side === "east" && edge.coord === stair.footprint[0];
  return arrives ? "open" : "guard";
}

/**
 * Openings for one edge. Shared segments with an interior room become doors, with the outdoors
 * glass doors, and a stair becomes an open passage. Exterior runs get windows; a main entrance
 * replaces the window of its edge with a door.
 */
function openingsFor(room: RoomDef, edge: Edge, house: HouseConfig, floorId: string): Opening[] {
  const neighbours = neighboursOf(edge, room, house, floorId);
  const openings: Opening[] = [];
  for (const neighbour of neighbours) {
    if (neighbour.kind === "stair") {
      const stair = house.stairs.find((s) => s.id === neighbour.stairId);
      if (stair !== undefined) {
        openings.push({ from: neighbour.from, to: neighbour.to, kind: stairEdgeKind(stair, floorId, edge), neighbourId: null });
      }
    } else if (neighbour.to - neighbour.from >= MIN_OPENING_RUN) {
      const kind = neighbour.kind === "interior" ? "door" : "glass-door";
      const width = kind === "door" ? DOOR_WIDTH : GLASS_DOOR_WIDTH;
      const centre = (neighbour.from + neighbour.to) / 2;
      openings.push({ from: centre - width / 2, to: centre + width / 2, kind, neighbourId: neighbour.roomId });
    }
  }

  const exposed = uncovered(edge.from, edge.to, neighbours);
  const entrance = (house.entrances ?? []).some((e) => e.roomId === room.id && e.side === edge.side);
  const glazed = (room.glazedSides ?? []).includes(edge.side);
  for (const gap of exposed) {
    const length = gap.to - gap.from;
    if (glazed && length >= MIN_OPENING_RUN) {
      // Full-height glass keeps a 0.25 m margin on each side for the wall corners.
      openings.push({ from: gap.from + 0.25, to: gap.to - 0.25, kind: "glass-wall", neighbourId: null });
    } else if (entrance && length >= DOOR_WIDTH) {
      const centre = (gap.from + gap.to) / 2;
      openings.push({ from: centre - DOOR_WIDTH / 2, to: centre + DOOR_WIDTH / 2, kind: "door", neighbourId: null });
    } else if (room.kind === "interior" && length >= MIN_WINDOW_RUN) {
      const width = Math.min(WINDOW_MAX_WIDTH, length - 1);
      const centre = (gap.from + gap.to) / 2;
      openings.push({ from: centre - width / 2, to: centre + width / 2, kind: "window", neighbourId: null });
    }
  }
  return openings.sort((a, b) => a.from - b.from);
}

/** Wall pieces along one edge, with the openings cut out. Each piece lies inside its room. */
function piecesAlongEdge(room: RoomDef, edge: Edge, openings: readonly Opening[], floorId: string): WallPiece[] {
  const line = edge.coord - (edge.outward * WALL_THICKNESS) / 2;
  const pieces: WallPiece[] = [];
  const push = (kind: WallKind, from: number, to: number, bottom: number, top: number) => {
    if (to - from > EPS && top - bottom > EPS) {
      pieces.push({ floorId, roomId: room.id, kind, along: edge.along, line, from, to, bottom, top });
    }
  };
  let cursor = edge.from;
  for (const opening of openings) {
    if (opening.from > cursor) push("wall", cursor, opening.from, 0, WALL_HEIGHT);
    const isOwner = opening.neighbourId === null || room.id < opening.neighbourId;
    if (opening.kind === "door") {
      push("wall", opening.from, opening.to, DOOR_HEIGHT, WALL_HEIGHT);
      if (isOwner) push("door", opening.from, opening.to, 0, DOOR_HEIGHT);
    } else if (opening.kind === "glass-door") {
      push("glass", opening.from, opening.to, 0, DOOR_HEIGHT);
      push("wall", opening.from, opening.to, DOOR_HEIGHT, WALL_HEIGHT);
    } else if (opening.kind === "guard") {
      push("railing", opening.from, opening.to, 0, RAILING_HEIGHT);
    } else if (opening.kind === "glass-wall") {
      push("glass", opening.from, opening.to, 0, WALL_HEIGHT);
    } else if (opening.kind === "window") {
      push("wall", opening.from, opening.to, 0, WINDOW_SILL);
      push("glass", opening.from, opening.to, WINDOW_SILL, WINDOW_HEAD);
      push("wall", opening.from, opening.to, WINDOW_HEAD, WALL_HEIGHT);
    }
    cursor = Math.max(cursor, opening.to);
  }
  if (edge.to > cursor) push("wall", cursor, edge.to, 0, WALL_HEIGHT);
  return pieces;
}

/** Outer edges of an outdoor space that no room or stair covers: a low railing. */
function railingsFor(room: RoomDef, edge: Edge, house: HouseConfig, floorId: string): WallPiece[] {
  const neighbours = neighboursOf(edge, room, house, floorId);
  return uncovered(edge.from, edge.to, neighbours).map((gap) => ({
    floorId,
    roomId: room.id,
    kind: "railing" as const,
    along: edge.along,
    line: edge.coord,
    from: gap.from,
    to: gap.to,
    bottom: 0,
    top: RAILING_HEIGHT,
  }));
}

/** All wall pieces of one floor, built from the room footprints. */
export function wallPieces(house: HouseConfig, floorId: string): WallPiece[] {
  const pieces: WallPiece[] = [];
  for (const room of house.rooms) {
    if (room.floorId !== floorId) continue;
    for (const edge of edgesOf(room.footprint)) {
      if (room.kind === "outdoor") {
        pieces.push(...railingsFor(room, edge, house, floorId));
      } else {
        pieces.push(...piecesAlongEdge(room, edge, openingsFor(room, edge, house, floorId), floorId));
      }
    }
  }
  return pieces;
}

/** Floor surfaces of one floor. Upper-floor rooms lose the stair opening; the stair landing is a plate. */
export function floorPlates(house: HouseConfig, floorId: string): FloorPlate[] {
  const plates: FloorPlate[] = [];
  const holes = house.stairs.filter((stair) => stair.toFloorId === floorId);
  for (const room of house.rooms) {
    if (room.floorId !== floorId) continue;
    let parts: Footprint[] = [room.footprint];
    for (const hole of holes) parts = parts.flatMap((part) => subtractRect(part, hole.footprint));
    for (const part of parts) plates.push({ floorId, id: room.id, finish: room.finish, footprint: part });
  }
  for (const stair of house.stairs.filter((s) => s.fromFloorId === floorId)) {
    plates.push({ floorId, id: stair.id, finish: "wood", footprint: stair.footprint });
  }
  return plates;
}

/** Steps of every stair, rising from the lower floor to the upper one. */
export function stairSteps(house: HouseConfig): StairStep[] {
  const steps: StairStep[] = [];
  for (const stair of house.stairs) {
    const lower = house.floors.find((f) => f.id === stair.fromFloorId);
    const upper = house.floors.find((f) => f.id === stair.toFloorId);
    if (lower === undefined || upper === undefined) continue;
    const [x, z, w, d] = stair.footprint;
    const run = w / STAIR_STEPS;
    const rise = (upper.elevation - lower.elevation) / STAIR_STEPS;
    // The stair climbs toward smaller x, where the upper floor's opening begins.
    for (let i = 0; i < STAIR_STEPS; i += 1) {
      steps.push({
        stairId: stair.id,
        footprint: [x + w - (i + 1) * run, z, run, d],
        bottom: lower.elevation,
        top: lower.elevation + (i + 1) * rise,
      });
    }
  }
  return steps;
}
