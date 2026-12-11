// Binding of the simulated Living Home devices to the scene attachment points.
//
// The backend owns the devices (src/smarthome/living_home.py). This module reads the generated contract
// (livingHomeContract.json), checks it against the frontend house and attachment registry, and derives a marker
// state for each device from the backend view and the tracked commands. It never sends a command and never changes
// a state: a marker shows what the backend reported, and a failed or denied command is shown as failed.

import type { DeviceView } from "../api/types";
import type { TrackedCommand } from "../home/commandTracking";
import { capabilityText } from "../home/deviceView";
import contract from "./livingHomeContract.json";
import { LIVING_HOME } from "./houseModel";
import {
  FURNITURE_ATTACHMENTS,
  openingAttachments,
  type AttachmentCapability,
  type AttachmentPoint,
} from "./livingAttachments";
import { closureForPosition } from "./livingCurtains";
import { MARKER_LABEL, type MarkerState, type SceneMarker } from "./livingMarkers";
import type { Vec3 } from "./livingPrimitives";

export const LIVING_HOME_ID = "home-living";

export interface LivingDeviceBinding {
  id: string;
  roomId: string;
  name: string;
  type: string;
  capabilities: string[];
  attachments: string[];
  at: Vec3;
}

export interface LivingBindings {
  bindings: LivingDeviceBinding[];
  /** Machine-readable problem codes. An empty list means every binding is valid. */
  problems: string[];
}

/** Backend capability name -> the attachment capabilities that can represent it. A curtain's position may be shown on a window. */
const ATTACHABLE: ReadonlyMap<string, readonly AttachmentCapability[]> = new Map<string, readonly AttachmentCapability[]>([
  ["on_off", ["power"]],
  ["brightness", ["brightness"]],
  ["position", ["position", "open-close"]],
  ["target_temperature", ["temperature"]],
  ["hvac_mode", ["mode"]],
  ["lock", ["lock"]],
  ["occupancy", ["occupancy"]],
  ["temperature", ["measure"]],
  ["humidity", ["measure"]],
]);

const ALL_ATTACHMENTS: readonly AttachmentPoint[] = [...FURNITURE_ATTACHMENTS, ...openingAttachments(LIVING_HOME)];

function field(record: object, key: string): unknown {
  return Reflect.get(record, key);
}

function isVec3(value: unknown): value is Vec3 {
  return Array.isArray(value) && value.length === 3 && value.every((n) => typeof n === "number" && Number.isFinite(n));
}

function isStringList(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

function isBinding(value: unknown): value is LivingDeviceBinding {
  if (typeof value !== "object" || value === null) return false;
  return (
    typeof field(value, "id") === "string" &&
    typeof field(value, "roomId") === "string" &&
    typeof field(value, "name") === "string" &&
    typeof field(value, "type") === "string" &&
    isStringList(field(value, "capabilities")) &&
    isStringList(field(value, "attachments")) &&
    isVec3(field(value, "at"))
  );
}

/** Reads the raw contract. Returns null when the shape is wrong, so the caller reports it instead of guessing. */
function parseContract(raw: unknown): { homeId: string; devices: LivingDeviceBinding[] } | null {
  if (typeof raw !== "object" || raw === null) return null;
  const homeId = field(raw, "homeId");
  const devices = field(raw, "devices");
  if (typeof homeId !== "string" || !Array.isArray(devices) || !devices.every(isBinding)) return null;
  return { homeId, devices };
}

/** A door or window is anchored at its base, so a device on an opening may sit at any height up to this bound. */
const MAX_OPENING_HEIGHT_M = 3.2;

/**
 * A device sits on its attachment point. A curtain serves two windows, so its anchor is their midpoint. A lock on a
 * door sits at handle height, which is inside the opening; furniture points must match their height exactly.
 */
function mean(values: readonly number[]): number {
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function anchoredAt(points: readonly AttachmentPoint[], at: Vec3): boolean {
  if (points.length === 0) return false;
  const centreX = mean(points.map((point) => point.at[0]));
  const centreY = mean(points.map((point) => point.at[1]));
  const centreZ = mean(points.map((point) => point.at[2]));
  const horizontal = Math.abs(at[0] - centreX) < 1e-6 && Math.abs(at[2] - centreZ) < 1e-6;
  const opening = points.some((point) => point.kind === "door" || point.kind === "window");
  const vertical = opening ? at[1] >= 0 && at[1] <= MAX_OPENING_HEIGHT_M : Math.abs(at[1] - centreY) < 1e-6;
  return horizontal && vertical;
}

/**
 * Checks each binding against the house and the attachment registry. The problem codes name the device or
 * attachment involved, so a failure in the contract is traceable to its source.
 */
export function livingBindings(raw: unknown = contract, attachments: readonly AttachmentPoint[] = ALL_ATTACHMENTS): LivingBindings {
  const parsed = parseContract(raw);
  if (parsed === null) return { bindings: [], problems: ["CONTRACT_SHAPE_INVALID"] };

  const problems: string[] = [];
  if (parsed.homeId !== LIVING_HOME_ID) problems.push(`HOME_ID_MISMATCH:${parsed.homeId}`);

  const roomIds = new Set(LIVING_HOME.rooms.map((room) => room.id));
  const attachmentById = new Map(attachments.map((point) => [point.id, point]));
  const usedAttachments = new Set<string>();
  const seenDevices = new Set<string>();

  for (const binding of parsed.devices) {
    if (seenDevices.has(binding.id)) problems.push(`DUPLICATE_DEVICE:${binding.id}`);
    seenDevices.add(binding.id);
    if (!roomIds.has(binding.roomId)) problems.push(`UNKNOWN_ROOM:${binding.id}:${binding.roomId}`);

    const points: AttachmentPoint[] = [];
    for (const attachmentId of binding.attachments) {
      const point = attachmentById.get(attachmentId);
      if (point === undefined) {
        problems.push(`UNKNOWN_ATTACHMENT:${binding.id}:${attachmentId}`);
        continue;
      }
      if (usedAttachments.has(attachmentId)) problems.push(`DUPLICATE_ATTACHMENT:${attachmentId}`);
      usedAttachments.add(attachmentId);
      if (point.roomId !== binding.roomId) problems.push(`ROOM_MISMATCH:${binding.id}:${attachmentId}`);
      points.push(point);
    }
    if (points.length === 0) problems.push(`NO_ATTACHMENT:${binding.id}`);
    else if (!anchoredAt(points, binding.at)) problems.push(`POSITION_MISMATCH:${binding.id}`);

    for (const capability of binding.capabilities) {
      const allowed = ATTACHABLE.get(capability);
      if (allowed === undefined) {
        problems.push(`UNSUPPORTED_CAPABILITY:${binding.id}:${capability}`);
        continue;
      }
      const attachable = points.some((point) => point.capabilities.some((offered) => allowed.includes(offered)));
      if (!attachable) problems.push(`CAPABILITY_NOT_ATTACHABLE:${binding.id}:${capability}`);
    }
  }

  return { bindings: parsed.devices, problems };
}

/** The most recent command that the backend has for this device, or undefined. */
function latestCommand(deviceId: string, commands: readonly TrackedCommand[]): TrackedCommand | undefined {
  let latest: TrackedCommand | undefined;
  for (const command of commands) {
    if (command.deviceId !== deviceId) continue;
    if (latest === undefined || command.updatedAt > latest.updatedAt) latest = command;
  }
  return latest;
}

/**
 * The marker state of one device. A failed or denied command overrides the confirmed state for display only:
 * the confirmed value stays the one the backend reported, so a failure never looks like a success.
 */
export function markerStateOf(device: DeviceView | undefined, commands: readonly TrackedCommand[]): MarkerState {
  if (device === undefined) return "unregistered";
  if (device.connectivity === "offline") return "offline";

  const latest = latestCommand(device.id, commands);
  if (latest !== undefined) {
    switch (latest.status) {
      case "awaiting_confirmation":
        return "approval";
      case "requested":
      case "dispatching":
      case "dispatched":
        return "pending";
      case "failed":
        return "failed";
      case "rejected":
        return "denied"; // policy or permission denial: the device was never asked to act
      case "cancelled":
        return "cancelled"; // the owner declined the plan before any device action
      case "expired":
        return "expired";
      case "timed_out":
      case "interrupted":
        return "unverified"; // the outcome is unknown; never reported as success or as failure
      case "succeeded":
        break;
    }
  }

  const primary = device.capabilities[0];
  if (primary === undefined) return "unknown";
  switch (primary.status) {
    case "confirmed":
    case "simulated":
      return "confirmed";
    case "pending":
      return "pending";
    case "stale":
      return "stale";
    case "offline":
      return "offline";
    case "unknown":
      return "unknown";
  }
}

/** The reported value of the device's first capability, in the same words the device drawer uses. */
function valueLabelOf(device: DeviceView | undefined): string {
  const primary = device?.capabilities[0];
  return primary === undefined ? "Chưa có dữ liệu" : capabilityText(primary);
}

/** One marker per binding. A binding without a registered backend device is shown as unregistered and does not respond. */
export function sceneMarkers(bindings: readonly LivingDeviceBinding[], devices: readonly DeviceView[], commands: readonly TrackedCommand[]): SceneMarker[] {
  const deviceById = new Map(devices.map((device) => [device.id, device]));
  return bindings.map((binding) => {
    const device = deviceById.get(binding.id);
    const state = markerStateOf(device, commands);
    return {
      deviceId: binding.id,
      roomId: binding.roomId,
      at: binding.at,
      label: binding.name,
      state,
      stateLabel: MARKER_LABEL[state],
      valueLabel: valueLabelOf(device),
    };
  });
}

/** Curtain attachment id -> the curtain panel it drives (its visual reference, e.g. "curtain-west"). */
const CURTAIN_PANEL_BY_ATTACHMENT: ReadonlyMap<string, string> = new Map(
  FURNITURE_ATTACHMENTS.filter((point) => point.kind === "curtain").map((point) => [point.id, point.visualRef]),
);

/**
 * The closure of each curtain panel, taken only from a confirmed backend position. A pending, stale, unknown or
 * offline value is left out, so the caller keeps the last confirmed geometry. A device with no attachment for its
 * panels contributes nothing.
 */
export function confirmedCurtainClosures(bindings: readonly LivingDeviceBinding[], devices: readonly DeviceView[]): Map<string, number> {
  const deviceById = new Map(devices.map((device) => [device.id, device]));
  const closures = new Map<string, number>();
  for (const binding of bindings) {
    const device = deviceById.get(binding.id);
    if (device === undefined || device.connectivity === "offline") continue;
    const position = device.capabilities.find((capability) => capability.kind === "position");
    if (position === undefined) continue;
    if (position.status !== "confirmed" && position.status !== "simulated") continue;
    if (typeof position.value !== "number") continue;
    const closure = closureForPosition(position.value);
    if (closure === null) continue;
    for (const attachmentId of binding.attachments) {
      const panel = CURTAIN_PANEL_BY_ATTACHMENT.get(attachmentId);
      if (panel !== undefined) closures.set(panel, closure);
    }
  }
  return closures;
}

/**
 * The closures to draw now. Each panel keeps its last confirmed closure and takes a newer one only when the backend
 * confirms it. This is what stops a pending or failed command from moving a curtain: such a command never produces a
 * confirmed value. When Living Home is not the active home, nothing is held, so no closure carries into another home.
 */
export function heldCurtainClosures(
  held: ReadonlyMap<string, number>,
  bindings: readonly LivingDeviceBinding[],
  devices: readonly DeviceView[],
  livingActive: boolean,
): Map<string, number> {
  if (!livingActive) return new Map();
  return new Map([...held, ...confirmedCurtainClosures(bindings, devices)]);
}

/**
 * Which backend home the session should make active. Living Home is chosen only when the session lists it; otherwise
 * the legacy home is used, even when the Living home is listed first.
 */
export function activeSessionHome<T extends { id: string }>(homes: readonly T[], wantsLiving: boolean): T | undefined {
  const living = homes.find((home) => home.id === LIVING_HOME_ID);
  if (wantsLiving && living !== undefined) return living;
  return homes.find((home) => home.id !== LIVING_HOME_ID) ?? homes[0];
}
