// Spatial artificial lighting of the Living Home: the mapping from registered light devices to lit fixtures.
//
// The backend owns the lights (src/smarthome/living_home.py: on/off and brightness 1-100 %). This module reads the
// confirmed state through deviceVisual() and decides how each fixture is drawn. It never sends a command and never
// stores a state of its own: a light changes only when the backend reports a new value.
//
// Each registered light is a fixed fixture with its own optic. Ceiling and pendant lights are downlights (spotlights
// aimed at the floor), so their light stays inside the room below them. Bedside and floor lamps are point lights with
// a short reach. No light has a colour or colour-temperature capability in the backend, so every fixture uses one
// fixed warm colour. That colour is a rendering choice, not a device value.

import type { CapabilityView, DeviceView } from "../api/types";
import { LIVING_HOME } from "./houseModel";
import { livingBindings, type LivingDeviceBinding } from "./livingDevices";
import { FURNITURE_ATTACHMENTS } from "./livingAttachments";
import type { QualityLevel } from "./livingQuality";
import type { Vec3 } from "./livingPrimitives";

/**
 * downlight: a spotlight aimed straight down. spot: a spotlight aimed at a point in the room. point: all directions.
 * Only a spot or downlight has a direction, so its light can be kept away from the walls it stands near.
 */
export type LightOptic = "downlight" | "spot" | "point";

export interface LightFixtureSpec {
  kind: "ceiling" | "pendant" | "bedside" | "floor-lamp";
  optic: LightOptic;
  /** Candela at full brightness. Real intensity follows the confirmed brightness value. */
  candela: number;
  /**
   * Candela of the room bounce: a low point light at the lamp that lights the walls and the ceiling the spot does not
   * reach. Zero for lamps that have no bounce (bedside and floor lamps stand against a wall).
   */
  bounceCandela: number;
  /** Distance in metres after which the light is cut off. Chosen so the light stays inside its room. */
  reach: number;
  /** Full cone angle in degrees, spots and downlights only. */
  beamDegrees?: number;
}

/** Fixed optical settings per fixture kind. A device has no optical capability, so these are not device values. */
export const LIGHT_FIXTURE_SPECS: Readonly<Record<LightFixtureSpec["kind"], LightFixtureSpec>> = {
  ceiling: { kind: "ceiling", optic: "downlight", candela: 14, reach: 4.2, beamDegrees: 80, bounceCandela: 21 },
  pendant: { kind: "pendant", optic: "downlight", candela: 7, reach: 3.2, beamDegrees: 55, bounceCandela: 5 },
  // Lamps stand close to a wall (0.45 to 0.6 m), so a point light would reach through it. A 90 degree spot aimed at
  // the centre of its room cannot point back at that wall, so the light stays in the room.
  bedside: { kind: "bedside", optic: "spot", candela: 3.0, reach: 2.2, beamDegrees: 90, bounceCandela: 0 },
  "floor-lamp": { kind: "floor-lamp", optic: "spot", candela: 4.0, reach: 3.0, beamDegrees: 90, bounceCandela: 0 },
};

/** Registered light device -> the fixture kind that draws it. Every registered light must appear here (see tests). */
export const LIGHT_DEVICE_KINDS: Readonly<Record<string, LightFixtureSpec["kind"]>> = {
  "lh-light-living-ceiling": "ceiling",
  "lh-light-living-floor": "floor-lamp",
  "lh-light-kitchen-ceiling": "ceiling",
  "lh-light-dining-pendant": "pendant",
  "lh-light-master-ceiling": "ceiling",
  "lh-light-master-bedside-a": "bedside",
  "lh-light-master-bedside-b": "bedside",
  "lh-light-guest-bedside": "bedside",
  "lh-light-bedroom2-bedside": "bedside",
};

/** Warm white of every fixture, roughly 2700 K. A rendering choice: the backend exposes no colour value. */
export const LIGHT_COLOUR = "#ffd9a6";

/** How many fixtures and which extras each quality level may draw. Mounted once per canvas, so the count is fixed. */
export const LIGHT_BUDGET: Readonly<Record<QualityLevel, { accents: boolean; downlightShadows: boolean }>> = {
  low: { accents: false, downlightShadows: false },
  medium: { accents: true, downlightShadows: false },
  high: { accents: true, downlightShadows: true },
};

export interface FixtureLighting {
  deviceId: string;
  roomId: string;
  kind: LightFixtureSpec["kind"];
  optic: LightOptic;
  candela: number;
  reach: number;
  bounceCandela: number;
  /** Reach of the room bounce: the distance to the nearest wall, so the bounce stays in the room. Zero without a bounce. */
  bounceReach: number;
  beamDegrees: number | undefined;
  /** Aim point of a spot: the room centre at lamp-table height. Undefined for a downlight, which aims straight down. */
  aim: Vec3 | undefined;
  /** Position of the lamp in house coordinates. */
  at: Vec3;
  /** Name of the scene part the fixture's emissive material is set on (its attachment's visual reference). */
  visualRef: string;
  /** Confirmed "on" state. False also for stale, unknown and offline readings. */
  lit: boolean;
  /** 0..1 from the confirmed brightness; 1 when the brightness is not reported. Zero when not lit. */
  intensity: number;
  /** Trust in the lit and intensity values; an unknown lamp is drawn unlit and identified as unknown by its marker. */
  knowledge: LightKnowledge;
}

/** The visual parts of the registered lights. Their emissive material follows the state; no other part does. */
export const LIGHT_FIXTURE_REFS: ReadonlySet<string> = new Set(
  FURNITURE_ATTACHMENTS.filter((point) => point.kind === "ceiling-light" || point.kind === "bedside-light" || point.kind === "floor-lamp")
    .map((point) => point.visualRef),
);

/** The state of one fixture from the confirmed device view. Pending keeps the last confirmed value, as the backend does. */
/**
 * How much the lamp state can be trusted, from the backend capability status:
 * - confirmed: a verified (or simulated, see the status legend) reading.
 * - pending: a command is waiting for verification; the last confirmed value is kept and marked pending.
 * - last-known: the reading is stale or the device is offline; the last value is kept, but it may be out of date.
 * - unknown: there is no reading. The lamp is drawn unlit, and it must not be read as a confirmed "off".
 */
export type LightKnowledge = "confirmed" | "pending" | "last-known" | "unknown";

export interface LightState {
  lit: boolean;
  /** 0..1 from the brightness reading; 1 when the brightness is not reported. Zero when not lit. */
  intensity: number;
  knowledge: LightKnowledge;
}

const UNKNOWN_LIGHT: LightState = { lit: false, intensity: 0, knowledge: "unknown" };

function knowledgeOf(device: DeviceView, onOff: CapabilityView): LightKnowledge {
  if (onOff.status === "pending") return "pending";
  if (onOff.status === "stale" || device.connectivity === "offline") return "last-known";
  return "confirmed";
}

export function lightStateOf(device: DeviceView | undefined): LightState {
  if (device === undefined) return UNKNOWN_LIGHT;
  const onOff = device.capabilities.find((c) => c.kind === "on_off");
  if (onOff === undefined || onOff.status === "unknown" || typeof onOff.value !== "boolean") return UNKNOWN_LIGHT;
  if (!onOff.value) return { lit: false, intensity: 0, knowledge: knowledgeOf(device, onOff) };
  const brightness = device.capabilities.find((c) => c.kind === "brightness");
  const reading = brightness?.status === "unknown" ? undefined : brightness?.value;
  return { lit: true, intensity: typeof reading === "number" ? reading / 100 : 1, knowledge: knowledgeOf(device, onOff) };
}

/** Aim point of a spot: the centre of its room at a low height, so the cone points into the room. */
function aimOf(spec: LightFixtureSpec, roomId: string): Vec3 | undefined {
  if (spec.optic !== "spot") return undefined;
  const room = LIVING_HOME.rooms.find((candidate) => candidate.id === roomId);
  if (room === undefined) return undefined;
  const [x, z, w, d] = room.footprint;
  return [x + w / 2, 0.8, z + d / 2];
}

/**
 * The beam a downlight can use in its room: the cone's floor radius must not pass the nearest wall. The specification
 * beam is the upper limit, so a light near a wall gets a narrower cone instead of lighting the next room.
 */
function fittedBeam(spec: LightFixtureSpec, roomId: string, at: Vec3): number | undefined {
  if (spec.beamDegrees === undefined) return undefined;
  if (spec.optic !== "downlight") return spec.beamDegrees;
  const room = LIVING_HOME.rooms.find((candidate) => candidate.id === roomId);
  if (room === undefined) return spec.beamDegrees;
  const [x, z, w, d] = room.footprint;
  const clearance = Math.min(at[0] - x, x + w - at[0], at[2] - z, z + d - at[2]);
  const fitted = (2 * Math.atan(clearance / at[1]) * 180) / Math.PI;
  return Math.min(spec.beamDegrees, fitted);
}

/**
 * Height of the surfaces that stand just beyond a wall (a kitchen counter, a bedside table). The bounce must not reach
 * them, because a shadowless light passes through the wall.
 */
export const BOUNCE_NEIGHBOUR_HEIGHT = 0.9;
/** Distance beyond the nearest wall that the bounce may still reach: the wall thickness and nearby furniture. */
export const BOUNCE_WALL_MARGIN = 0.5;
/** Longest bounce reach in metres. Limits the cost and the spill into a room farther away. */
export const BOUNCE_MAX_REACH = 3.6;

/**
 * Reach of the room bounce. It must reach the walls of the room, which sit about 2.5 m from a ceiling lamp, but it stops
 * before the neighbouring room's counters and floor (a shadowless light cannot be stopped by a wall). The reach is the
 * distance to a surface 0.5 m beyond the nearest wall at counter height, capped at BOUNCE_MAX_REACH.
 */
function bounceReachOf(spec: LightFixtureSpec, roomId: string, at: Vec3): number {
  if (spec.bounceCandela === 0) return 0;
  const room = LIVING_HOME.rooms.find((candidate) => candidate.id === roomId);
  if (room === undefined) return 0;
  const [x, z, w, d] = room.footprint;
  const clearance = Math.min(at[0] - x, x + w - at[0], at[2] - z, z + d - at[2]);
  const beyondWall = clearance + BOUNCE_WALL_MARGIN;
  const drop = at[1] - BOUNCE_NEIGHBOUR_HEIGHT;
  return Math.min(BOUNCE_MAX_REACH, Math.hypot(beyondWall, drop));
}

/** The lights of the Living Home, with their confirmed state. Bindings come from the checked contract. */
export function lightingPlan(devices: readonly DeviceView[], bindings: readonly LivingDeviceBinding[] = livingBindings().bindings): FixtureLighting[] {
  const deviceById = new Map(devices.map((device) => [device.id, device]));
  const attachmentById = new Map(FURNITURE_ATTACHMENTS.map((point) => [point.id, point]));
  const plan: FixtureLighting[] = [];
  for (const binding of bindings) {
    const kind = LIGHT_DEVICE_KINDS[binding.id];
    const attachmentId = binding.attachments[0];
    const attachment = attachmentId === undefined ? undefined : attachmentById.get(attachmentId);
    if (kind === undefined || attachment === undefined) continue;
    const spec = LIGHT_FIXTURE_SPECS[kind];
    const state = lightStateOf(deviceById.get(binding.id));
    plan.push({
      deviceId: binding.id,
      roomId: binding.roomId,
      kind,
      optic: spec.optic,
      candela: spec.candela,
      reach: spec.reach,
      bounceCandela: spec.bounceCandela,
      bounceReach: bounceReachOf(spec, binding.roomId, attachment.at),
      beamDegrees: fittedBeam(spec, binding.roomId, attachment.at),
      aim: aimOf(spec, binding.roomId),
      at: attachment.at,
      visualRef: attachment.visualRef,
      lit: state.lit,
      intensity: state.intensity,
      knowledge: state.knowledge,
    });
  }
  return plan;
}

/** The fixtures a quality level draws. Ceiling downlights are always kept, so the essential lighting survives on Low. */
export function budgetedFixtures(plan: readonly FixtureLighting[], quality: QualityLevel): FixtureLighting[] {
  return plan.filter((fixture) => fixture.optic === "downlight" || LIGHT_BUDGET[quality].accents);
}

/** Emissive strength of a fixture part: zero when off, rising with the confirmed brightness when on. */
export function emissiveStrength(fixture: Pick<FixtureLighting, "lit" | "intensity">): number {
  return fixture.lit ? 0.25 + 1.1 * fixture.intensity : 0;
}

/** Light emitted by a fixture in candela: zero when off, proportional to the confirmed brightness when on. */
export function emittedCandela(fixture: Pick<FixtureLighting, "lit" | "intensity" | "candela">): number {
  return fixture.lit ? fixture.candela * fixture.intensity : 0;
}

