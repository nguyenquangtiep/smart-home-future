import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { floorPrimitives } from "./livingFurnishing";
import { curtainPanel, type CurtainPanelSource } from "./livingCurtains";
import type { Primitive } from "./livingPrimitives";

// A curtain panel must not pass through furniture in its room at any supported position. The check uses axis-aligned
// boxes around each primitive. It ignores rotation, so it can report a clash that a rotated part would not have. That
// is the safe direction: a reported clash is checked by hand, a missed one is not acceptable.

/** Supported confirmed positions, as closures: 100 % open is 0, 0 % closed is 1. */
const CLOSURES = [0, 0.25, 0.5, 0.75, 1] as const;

/** Clearance margin in metres: touching surfaces are not a clash. */
const EPSILON = 0.005;

interface Extent {
  id: string;
  min: readonly [number, number, number];
  max: readonly [number, number, number];
}

/** Height of the floor a room is on. `floorPrimitives` lifts furniture by this amount; a bare panel is not lifted. */
function floorElevationOf(roomId: string): number {
  const floorId = LIVING_HOME.rooms.find((room) => room.id === roomId)?.floorId;
  return LIVING_HOME.floors.find((floor) => floor.id === floorId)?.elevation ?? 0;
}

function extentOf(p: Primitive, elevation = 0): Extent {
  const [x, baseY, z] = p.at;
  const y = baseY + elevation;
  let half: readonly [number, number, number];
  if (p.shape === "box") half = [p.size[0] / 2, p.size[1] / 2, p.size[2] / 2];
  else if (p.shape === "soft") half = p.halfSize;
  else if (p.shape === "curtain") half = [p.width / 2, p.height / 2, p.amplitude];
  else if (p.shape === "sphere") half = p.squash ? [p.radius * p.squash[0], p.radius * p.squash[1], p.radius * p.squash[2]] : [p.radius, p.radius, p.radius];
  else half = [p.radius * p.scale[0], p.height / 2, p.radius * p.scale[1]];
  return {
    id: p.id,
    min: [x - half[0], y - half[1], z - half[2]],
    max: [x + half[0], y + half[1], z + half[2]],
  };
}

function overlaps(a: Extent, b: Extent): boolean {
  return [0, 1, 2].every((axis) => a.min[axis]! < b.max[axis]! - EPSILON && b.min[axis]! < a.max[axis]! - EPSILON);
}

/** Furniture of a room, as extents, without the curtain panels and their rail. */
function roomFurniture(roomId: string): Extent[] {
  const floors = LIVING_HOME.floors.map((floor) => floor.id);
  return floorPrimitives(LIVING_HOME, floors)
    .filter((p) => p.roomId === roomId && p.shape !== "curtain" && !p.id.endsWith("-track"))
    .map((p) => extentOf(p));
}

/** Every curtain window of the house, with its room. */
function curtainSources(): CurtainPanelSource[] {
  const floors = LIVING_HOME.floors.map((floor) => floor.id);
  return floorPrimitives(LIVING_HOME, floors)
    .filter((p): p is Extract<Primitive, { shape: "curtain" }> => p.shape === "curtain" && p.id.endsWith("-west"))
    .map((p) => ({ spec: p.curtain.spec, side: "west" as const }));
}

describe("curtain clearance", () => {
  for (const source of curtainSources()) {
    const { roomId, idPrefix } = source.spec;
    it(`${idPrefix} panels clear the furniture of ${roomId} at every supported position`, () => {
      const furniture = roomFurniture(roomId);
      const clashes: string[] = [];
      for (const closure of CLOSURES) {
        for (const side of ["west", "east"] as const) {
          const panel = extentOf(curtainPanel({ spec: source.spec, side }, closure), floorElevationOf(roomId));
          for (const part of furniture) {
            if (overlaps(panel, part)) clashes.push(`closure ${closure} ${panel.id} x ${part.id}`);
          }
        }
      }
      expect(clashes).toEqual([]);
    });
  }
});
