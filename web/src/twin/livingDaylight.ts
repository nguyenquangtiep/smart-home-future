// Shared daylight engine for the Living home. Every registered window opening gets one daylight source, derived from
// its curtain spec (the canonical window geometry) and the footprint of its room, so a new window needs configuration
// rather than a new algorithm.
//
// What it models: diffuse daylight entering through an opening. Each source is an unshadowed point light placed just
// outside its glass, aimed by distance falloff only. Its strength is the shared daylight factor times the openness of
// the curtain panels that cover that opening. Sunlight is not modelled here: the directional sun keeps its shadow map,
// and the curtain fabric casts its own shadow, so a closed curtain also stops sunlight through its window.
//
// Reach: a point light ignores walls, so each source is limited to its own room. Its reach is the distance from the
// source to the far corner of its room floor, so the light fades out before it reaches the next room. The living room
// keeps the approved reach, so the approved noon look is unchanged; see LIVING_APPROVED_REACH.
//
// What it does not model: light transport between rooms, reflected light from walls, or physically exact daylight.
// Image brightness is the only measurement of the result (see web/qa/phase5c-closeout-compare.py).

import type { CurtainSpec } from "./livingCurtains";
import { windowOpenness } from "./livingCurtainMotion";
import type { Footprint } from "./houseModel";
import type { Primitive } from "./livingPrimitives";

/** Strength of a daylight source at full daylight and full openness. The approved living-room value. */
export const DAYLIGHT_SOURCE_INTENSITY = 6;
/** Height of every daylight source above the floor, in metres. The approved living-room value. */
export const DAYLIGHT_SOURCE_HEIGHT = 1.9;
/** Distance from the wall line to a daylight source, outside the building, in metres. The approved living-room value. */
export const DAYLIGHT_SOURCE_OUTSET = 0.67;
/** Distance falloff exponent of every daylight source. The approved living-room value. */
export const DAYLIGHT_SOURCE_DECAY = 2;
/** Reach of the living-room source in metres. Kept as approved so the noon scene does not change. */
export const DAYLIGHT_SOURCE_DISTANCE = 12;
/**
 * Half angle of the daylight cone, in radians. Each source is a spotlight aimed at its room centre, so light goes into
 * the room and not out through the window's back. A wide cone keeps the approved living-room look.
 */
export const DAYLIGHT_SOURCE_ANGLE = 1.3;

/** Curtain sets whose reach stays at the approved value instead of their room footprint (configuration, not algorithm). */
const LIVING_APPROVED_REACH: ReadonlySet<string> = new Set(["curtain"]);

/** One registered window opening: the curtain set that covers it, and where its daylight source sits. */
export interface DaylightOpening {
  /** Curtain set id prefix, e.g. "curtain" for the living room. Unique per opening. */
  id: string;
  roomId: string;
  /** Drawn panel ids that cover this opening (the west and east panels of the curtain set). */
  panelIds: readonly string[];
  /** Position of the daylight source, just outside the glass. */
  position: readonly [number, number, number];
  /** Point the source is aimed at: the centre of its room floor. */
  target: readonly [number, number, number];
  /** Distance at which the source fades to zero, in metres. */
  reach: number;
}

/** A registered curtain set as the house places it: its window spec, its floor and its room footprint. */
export interface CurtainWindow {
  spec: CurtainSpec;
  /** Height of the floor the window is on, in metres (0 on the ground floor). */
  elevation: number;
  /** Footprint [x, z, width, depth] of the room the window belongs to. */
  footprint: Footprint;
}

/** Distance from a point to the farthest corner of a room floor at the given height. */
function farthestCornerDistance(from: readonly [number, number, number], footprint: Footprint, floorHeight: number): number {
  const [x, z, width, depth] = footprint;
  const corners: readonly (readonly [number, number])[] = [
    [x, z],
    [x + width, z],
    [x, z + depth],
    [x + width, z + depth],
  ];
  const distances = corners.map((corner) => Math.hypot(corner[0] - from[0], floorHeight - from[1], corner[1] - from[2]));
  return Math.max(...distances);
}

/** The window opening a curtain window describes. The room is on the inward side of the wall, so the source is outward. */
export function daylightOpeningFor(window: CurtainWindow): DaylightOpening {
  const { spec, elevation, footprint } = window;
  const outward = -Math.sign(spec.inward);
  const position: [number, number, number] = [(spec.windowFrom + spec.windowTo) / 2, elevation + DAYLIGHT_SOURCE_HEIGHT, spec.wallLine + outward * DAYLIGHT_SOURCE_OUTSET];
  const [fx, fz, fw, fd] = footprint;
  return {
    id: spec.idPrefix,
    roomId: spec.roomId,
    panelIds: [`${spec.idPrefix}-west`, `${spec.idPrefix}-east`],
    position,
    target: [fx + fw / 2, elevation, fz + fd / 2],
    reach: LIVING_APPROVED_REACH.has(spec.idPrefix) ? DAYLIGHT_SOURCE_DISTANCE : farthestCornerDistance(position, footprint, elevation),
  };
}

/**
 * The distinct curtain windows of a house, read from its placed curtain panels. A panel's height above its floor is
 * half the curtain height, so the floor elevation is what remains of its height. Panels of one set share one window.
 * Rooms are matched by id; a window whose room is missing is skipped rather than given a guessed footprint.
 */
export function curtainWindowsOf(primitives: readonly Primitive[], rooms: readonly { id: string; footprint: Footprint }[]): CurtainWindow[] {
  const byPrefix = new Map<string, CurtainWindow>();
  for (const primitive of primitives) {
    if (primitive.shape !== "curtain") continue;
    const spec = primitive.curtain.spec;
    if (byPrefix.has(spec.idPrefix)) continue;
    const footprint = rooms.find((room) => room.id === spec.roomId)?.footprint;
    if (footprint === undefined) continue;
    byPrefix.set(spec.idPrefix, { spec, elevation: primitive.at[1] - spec.height / 2, footprint });
  }
  return [...byPrefix.values()];
}

/** One daylight opening for every curtain window of the house. */
export function daylightOpenings(windows: readonly CurtainWindow[]): DaylightOpening[] {
  return windows.map(daylightOpeningFor);
}

/**
 * Light strength of one opening. It scales with the shared daylight factor (zero at night, so curtains add nothing
 * after dark) and with how open this opening's panels are as drawn this frame.
 */
export function openingIntensity(opening: DaylightOpening, drawnClosures: ReadonlyMap<string, number>, daylightFactor: number): number {
  const closures = opening.panelIds.flatMap((id) => {
    const closure = drawnClosures.get(id);
    return closure === undefined ? [] : [closure];
  });
  const factor = Number.isFinite(daylightFactor) ? Math.min(1, Math.max(0, daylightFactor)) : 0;
  return DAYLIGHT_SOURCE_INTENSITY * factor * windowOpenness(closures);
}

/** Height of the diffuse light above its room floor, in metres: mid-height of a room, so the light stays off the floor below. */
export const DIFFUSE_SOURCE_HEIGHT = 1.5;
/** Strength of a room's diffuse daylight per unit of window admittance, at full daylight and full openness. Calibrated, see section 18.20. */
export const DIFFUSE_SOURCE_INTENSITY = 8;

/**
 * Room-local diffuse daylight: light scattered and reflected inside one room. One soft point light per room, at the room
 * centre. Its reach is the room's inscribed radius (half the shorter side), so no light passes a wall in plan, and it is
 * too short to reach a floor below or above. No shadow map is needed for this isolation.
 */
export interface DiffuseSource {
  roomId: string;
  position: readonly [number, number, number];
  reach: number;
  /** Glazed area over floor area. A room with twice the glazing per floor metre gets twice the diffuse light. */
  admittance: number;
  /** Panel ids of every curtain set in the room, so openness is the room's average. */
  panelIds: readonly string[];
}

/** One diffuse source per room that has at least one window. Rooms without windows get none. */
export function diffuseSourcesOf(windows: readonly CurtainWindow[], rooms: readonly { id: string; footprint: Footprint }[]): DiffuseSource[] {
  const byRoom = new Map<string, CurtainWindow[]>();
  for (const window of windows) {
    byRoom.set(window.spec.roomId, [...(byRoom.get(window.spec.roomId) ?? []), window]);
  }
  return rooms.flatMap((room) => {
    const roomWindows = byRoom.get(room.id);
    if (roomWindows === undefined || roomWindows.length === 0) return [];
    const [x, z, width, depth] = room.footprint;
    const first = roomWindows[0];
    if (first === undefined) return [];
    const glazed = roomWindows.reduce((sum, window) => sum + (window.spec.windowTo - window.spec.windowFrom) * window.spec.height, 0);
    return [
      {
        roomId: room.id,
        position: [x + width / 2, first.elevation + DIFFUSE_SOURCE_HEIGHT, z + depth / 2],
        reach: Math.min(width, depth) / 2,
        admittance: glazed / (width * depth),
        panelIds: roomWindows.flatMap((window) => [`${window.spec.idPrefix}-west`, `${window.spec.idPrefix}-east`]),
      },
    ];
  });
}

/** Diffuse strength of one room: zero at night, and it follows the average openness of the room's curtains. */
export function diffuseIntensity(source: DiffuseSource, drawnClosures: ReadonlyMap<string, number>, daylightFactor: number): number {
  const closures = source.panelIds.flatMap((id) => {
    const closure = drawnClosures.get(id);
    return closure === undefined ? [] : [closure];
  });
  const factor = Number.isFinite(daylightFactor) ? Math.min(1, Math.max(0, daylightFactor)) : 0;
  return DIFFUSE_SOURCE_INTENSITY * factor * source.admittance * windowOpenness(closures);
}
