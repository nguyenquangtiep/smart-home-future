// Presentation helpers for DeviceView. They read backend data and add no outcomes of their own.

import type { CapabilityKind, CapabilityView, DeviceView, DisplayStatus } from "../api/types";
import { formatPendingValue, formatValue } from "./labels";

/**
 * Shown when a device has no reading to display. A guest's device has no door-lock or occupancy reading
 * at all (the server removes it), so this says "nothing is shown" instead of "no data yet" or "unknown".
 */
export const NO_VISIBLE_READING = "Không hiển thị số liệu";

/** Capabilities a person may change from the UI. Sensors are read-only. Lock is special-cased. */
export const CONTROLLABLE_KINDS: ReadonlySet<CapabilityKind> = new Set<CapabilityKind>([
  "on_off",
  "brightness",
  "position",
  "target_temperature",
  "hvac_mode",
  "lock",
]);

/** Ranges and options mirror src/smarthome/domain/capabilities.py. The backend stays the authority. */
export const HVAC_OPTIONS = ["cool", "dry", "fan_only", "auto"] as const;
export const TARGET_TEMPERATURE_RANGE = { min: 16, max: 30, step: 0.5 } as const;

export function isControllable(device: DeviceView, capability: CapabilityView): boolean {
  return device.connectivity !== "offline" && CONTROLLABLE_KINDS.has(capability.kind);
}

/**
 * A stale reading is the last value the device reported, not a current one. It is written as "Lần cuối …" so the
 * number never reads as the present state (M-01). Redaction and the stored value are unchanged.
 */
export function readingValueText(kind: CapabilityKind, value: CapabilityView["value"], status: DisplayStatus): string {
  const text = formatValue(kind, value);
  return status === "stale" ? `Lần cuối ${text}` : text;
}

export function capabilityText(capability: CapabilityView): string {
  if (capability.status === "pending" && capability.pending_value !== null) {
    return `${formatValue(capability.kind, capability.value)} → ${formatPendingValue(capability.kind, capability.pending_value)}`;
  }
  return readingValueText(capability.kind, capability.value, capability.status);
}

/** The first reported value of a kind across the devices, or null when none has reported (the home summary tile). */
export function homeReading(devices: DeviceView[], kind: CapabilityKind): string | null {
  for (const device of devices) {
    const capability = device.capabilities.find((x) => x.kind === kind && x.value !== null);
    if (capability !== undefined) return readingValueText(kind, capability.value, capability.status);
  }
  return null;
}

/** The first readable capability is the value shown on a card. */
export function primaryCapability(device: DeviceView): CapabilityView | undefined {
  return device.capabilities[0];
}

/** Text of the main reading, or NO_VISIBLE_READING when the device exposes no reading. */
export function readingText(device: DeviceView): string {
  const main = primaryCapability(device);
  return main !== undefined ? capabilityText(main) : NO_VISIBLE_READING;
}

/**
 * Status of the main reading, or null when there is nothing to show. An offline device is always
 * offline. No reading and no status means no badge: never a default "unknown" for a hidden reading.
 */
export function readingStatus(device: DeviceView): DisplayStatus | null {
  if (device.connectivity === "offline") return "offline";
  return primaryCapability(device)?.status ?? null;
}

export function roomName(rooms: { id: string; name: string }[], roomId: string): string {
  return rooms.find((room) => room.id === roomId)?.name ?? "Chưa gán phòng";
}

