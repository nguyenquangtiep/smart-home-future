// Presentation helpers for DeviceView. They read backend data and add no outcomes of their own.

import type { CapabilityKind, CapabilityView, DeviceView } from "../api/types";
import { formatValue } from "./labels";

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

export function capabilityText(capability: CapabilityView): string {
  if (capability.status === "pending" && capability.pending_value !== null) {
    return `${formatValue(capability.kind, capability.value)} → ${formatValue(capability.kind, capability.pending_value)}`;
  }
  return formatValue(capability.kind, capability.value);
}

/** The first readable capability is the value shown on a card. */
export function primaryCapability(device: DeviceView): CapabilityView | undefined {
  return device.capabilities[0];
}

export function roomName(rooms: { id: string; name: string }[], roomId: string): string {
  return rooms.find((room) => room.id === roomId)?.name ?? "Chưa gán phòng";
}

