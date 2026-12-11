// Semantic attachment points for future smart devices. Each point says where a device would sit in the house,
// which visual part of the scene represents it, and the capabilities it would have. This is preparation for the
// device-to-scene mapping of Phase 4. It registers no device, calls no API and controls nothing: a point is only a
// place in the scene. Preview fixtures here are architectural drawings, not verified telemetry.
//
// A device without a drawn model (fan, air conditioner, sensor) refers to DEVICE_MARKER_REF: the scene draws a state
// marker there instead. Every other point refers to a drawn part, so no point points at something the scene does not draw.

import type { HouseConfig } from "./houseModel";
import { wallPieces } from "./livingGeometry";
import type { Vec3 } from "./livingPrimitives";

export const ATTACHMENT_KINDS = [
  "ceiling-light",
  "bedside-light",
  "floor-lamp",
  "television",
  "curtain",
  "air-conditioner",
  "kitchen-appliance",
  "ceiling-fan",
  "sensor",
  "door",
  "window",
] as const;
export type AttachmentKind = (typeof ATTACHMENT_KINDS)[number];

/** Intended capabilities. A device would use only the ones its kind allows; none is connected yet. */
export const ATTACHMENT_CAPABILITIES = [
  "power",
  "brightness",
  "colour-temperature",
  "input",
  "position",
  "mode",
  "temperature",
  "lock",
  "open-close",
  "occupancy",
  "measure",
] as const;

/**
 * Visual reference of a device that has no drawn model yet (a fan, an air conditioner, a sensor). The device layer
 * draws a state marker there. Only these points may use it; every other point must name a drawn part.
 */
export const DEVICE_MARKER_REF = "device-marker";
export type AttachmentCapability = (typeof ATTACHMENT_CAPABILITIES)[number];

export interface AttachmentPoint {
  id: string;
  kind: AttachmentKind;
  roomId: string;
  /** Position in plan metres and height above the ground, in the house coordinate convention. */
  at: Vec3;
  /**
   * Id of the visual part that represents the device: a primitive id from livingFurniture.ts or livingInterior.ts,
   * or, for doors and windows, the wall opening's key from `openingKey`.
   */
  visualRef: string;
  capabilities: readonly AttachmentCapability[];
}

/** Capabilities each kind may use. Anything else is rejected by the tests. */
export const KIND_CAPABILITIES: Readonly<Record<AttachmentKind, readonly AttachmentCapability[]>> = {
  "ceiling-light": ["power", "brightness", "colour-temperature"],
  "bedside-light": ["power", "brightness"],
  "floor-lamp": ["power", "brightness"],
  television: ["power", "input"],
  curtain: ["position"],
  "air-conditioner": ["power", "mode", "temperature"],
  "kitchen-appliance": ["power"],
  "ceiling-fan": ["power"],
  sensor: ["occupancy", "measure"],
  door: ["lock", "open-close"],
  window: ["open-close"],
};

/** Fixed attachment points for the furniture and fixtures that the scene draws. */
export const FURNITURE_ATTACHMENTS: readonly AttachmentPoint[] = [
  { id: "att-living-ceiling", kind: "ceiling-light", roomId: "lh-living", at: [5.5, 2.79, 2.5], visualRef: "ceiling-strip", capabilities: KIND_CAPABILITIES["ceiling-light"] },
  { id: "att-kitchen-ceiling", kind: "ceiling-light", roomId: "lh-kitchen", at: [9.8, 2.79, 2.0], visualRef: "kitchen-ceiling-strip", capabilities: KIND_CAPABILITIES["ceiling-light"] },
  { id: "att-dining-pendant", kind: "ceiling-light", roomId: "lh-dining", at: [1.3, 1.85, 5.2], visualRef: "dining-pendant-shade", capabilities: KIND_CAPABILITIES["ceiling-light"] },
  { id: "att-master-ceiling", kind: "ceiling-light", roomId: "lh-master", at: [3.0, 2.79, 2.5], visualRef: "master-ceiling-strip", capabilities: KIND_CAPABILITIES["ceiling-light"] },
  { id: "att-master-bedside-west", kind: "bedside-light", roomId: "lh-master", at: [0.6, 0.6, 1.0], visualRef: "master-bedside-lamp-west", capabilities: KIND_CAPABILITIES["bedside-light"] },
  { id: "att-master-bedside-east", kind: "bedside-light", roomId: "lh-master", at: [0.6, 0.6, 3.9], visualRef: "master-bedside-lamp-east", capabilities: KIND_CAPABILITIES["bedside-light"] },
  { id: "att-guest-bedside", kind: "bedside-light", roomId: "lh-guest", at: [9.3, 0.62, 5.1], visualRef: "guest-bedside-lamp", capabilities: KIND_CAPABILITIES["bedside-light"] },
  { id: "att-bedroom2-bedside", kind: "bedside-light", roomId: "lh-bedroom-2", at: [9.2, 0.6, 0.5], visualRef: "bedroom2-bedside-lamp", capabilities: KIND_CAPABILITIES["bedside-light"] },
  { id: "att-living-floor-lamp", kind: "floor-lamp", roomId: "lh-living", at: [3.45, 1.5, 0.75], visualRef: "lamp-shade", capabilities: KIND_CAPABILITIES["floor-lamp"] },
  { id: "att-living-television", kind: "television", roomId: "lh-living", at: [7.83, 1.3, 3.6], visualRef: "tv-screen", capabilities: KIND_CAPABILITIES.television },
  { id: "att-living-curtain-west", kind: "curtain", roomId: "lh-living", at: [3.4, 1.37, 0.24], visualRef: "curtain-west", capabilities: KIND_CAPABILITIES.curtain },
  { id: "att-living-curtain-east", kind: "curtain", roomId: "lh-living", at: [7.6, 1.37, 0.24], visualRef: "curtain-east", capabilities: KIND_CAPABILITIES.curtain },
  { id: "att-guest-curtain-west", kind: "curtain", roomId: "lh-guest", at: [9.45, 1.37, 7.76], visualRef: "guest-curtain-west", capabilities: KIND_CAPABILITIES.curtain },
  { id: "att-guest-curtain-east", kind: "curtain", roomId: "lh-guest", at: [10.55, 1.37, 7.76], visualRef: "guest-curtain-east", capabilities: KIND_CAPABILITIES.curtain },
  { id: "att-master-curtain-west", kind: "curtain", roomId: "lh-master", at: [2.25, 1.37, 0.24], visualRef: "master-curtain-west", capabilities: KIND_CAPABILITIES.curtain },
  { id: "att-master-curtain-east", kind: "curtain", roomId: "lh-master", at: [3.75, 1.37, 0.24], visualRef: "master-curtain-east", capabilities: KIND_CAPABILITIES.curtain },
  { id: "att-bedroom2-curtain-west", kind: "curtain", roomId: "lh-bedroom-2", at: [6.985, 1.37, 0.2], visualRef: "bedroom2-curtain-west", capabilities: KIND_CAPABILITIES.curtain },
  { id: "att-bedroom2-curtain-east", kind: "curtain", roomId: "lh-bedroom-2", at: [9.015, 1.37, 0.2], visualRef: "bedroom2-curtain-east", capabilities: KIND_CAPABILITIES.curtain },
  { id: "att-living-ac", kind: "air-conditioner", roomId: "lh-living", at: [7.74, 2.42, 4.45], visualRef: "ac-body", capabilities: KIND_CAPABILITIES["air-conditioner"] },
  { id: "att-kitchen-cooktop", kind: "kitchen-appliance", roomId: "lh-kitchen", at: [9.8, 0.91, 0.46], visualRef: "kitchen-cooktop", capabilities: KIND_CAPABILITIES["kitchen-appliance"] },
  { id: "att-kitchen-fridge", kind: "kitchen-appliance", roomId: "lh-kitchen", at: [11.5, 0.95, 0.45], visualRef: "kitchen-fridge-body", capabilities: KIND_CAPABILITIES["kitchen-appliance"] },
  { id: "att-kitchen-oven", kind: "kitchen-appliance", roomId: "lh-kitchen", at: [10.55, 0.44, 0.755], visualRef: "kitchen-oven-front", capabilities: KIND_CAPABILITIES["kitchen-appliance"] },
  // Devices without a drawn model yet: state markers only (see DEVICE_MARKER_REF).
  { id: "att-master-ac", kind: "air-conditioner", roomId: "lh-master", at: [5.85, 2.35, 3.8], visualRef: DEVICE_MARKER_REF, capabilities: KIND_CAPABILITIES["air-conditioner"] },
  { id: "att-study-fan", kind: "ceiling-fan", roomId: "lh-study", at: [10.0, 2.55, 7.0], visualRef: DEVICE_MARKER_REF, capabilities: KIND_CAPABILITIES["ceiling-fan"] },
  { id: "att-living-motion", kind: "sensor", roomId: "lh-living", at: [5.0, 2.6, 4.6], visualRef: DEVICE_MARKER_REF, capabilities: KIND_CAPABILITIES.sensor },
  { id: "att-living-climate", kind: "sensor", roomId: "lh-living", at: [4.0, 1.4, 4.5], visualRef: DEVICE_MARKER_REF, capabilities: KIND_CAPABILITIES.sensor },
];

/** The key of a wall opening, used as the visual reference of a door or window attachment. */
export function openingKey(floorId: string, roomId: string, along: string, line: number, from: number): string {
  return `${floorId}:${roomId}:${along}:${line.toFixed(2)}:${from.toFixed(2)}`;
}

/**
 * Attachment points for every door and window of the house, placed at the middle of each opening. Doors are
 * architectural openings, so they carry the `door` kind; windows and glass doors carry `window`.
 */
export function openingAttachments(house: HouseConfig): AttachmentPoint[] {
  return house.floors.flatMap((floor) =>
    wallPieces(house, floor.id)
      .filter((piece) => piece.kind === "door" || piece.kind === "glass")
      .map((piece): AttachmentPoint => {
        const mid = (piece.from + piece.to) / 2;
        const [x, z] = piece.along === "x" ? [mid, piece.line] : [piece.line, mid];
        const kind: AttachmentKind = piece.kind === "door" ? "door" : "window";
        const visualRef = openingKey(floor.id, piece.roomId, piece.along, piece.line, piece.from);
        return {
          id: `att-opening-${visualRef}`,
          kind,
          roomId: piece.roomId,
          at: [x, piece.bottom, z],
          visualRef,
          capabilities: KIND_CAPABILITIES[kind],
        };
      }),
  );
}
