// Confirmed state of the registered appliances of the Living Home (television, ceiling fan, air conditioners).
//
// The scene draws these from the same confirmed device data as the lights and curtains. Only a trusted reading is
// shown as a finished state: a stale, unknown or offline reading is "unknown" and is never drawn as "off". A pending
// command does not change the drawn state, because the backend has not confirmed it. This module never sends a
// command and never changes a state.

import type { CapabilityKind, DeviceView } from "../api/types";
import { trusted } from "./deviceVisual";
import { DEVICE_MARKER_REF, FURNITURE_ATTACHMENTS } from "./livingAttachments";
import type { LivingDeviceBinding } from "./livingDevices";
import type { Vec3 } from "./livingPrimitives";

export type ApplianceKind = "television" | "fan" | "air-conditioner";
export type ApplianceSwitch = "on" | "off" | "unknown";
export type AirMode = "cool" | "dry" | "fan_only" | "auto";

export interface ApplianceState {
  deviceId: string;
  roomId: string;
  kind: ApplianceKind;
  at: Vec3;
  /** Confirmed power state. "unknown" when the reading is not trusted. */
  power: ApplianceSwitch;
  /** Confirmed operating mode of an air conditioner, or null when it is unknown or not reported. */
  mode: AirMode | null;
}

/** Backend device type -> appliance kind. Other device types are not appliances here. */
const APPLIANCE_KIND_BY_TYPE: Readonly<Record<string, ApplianceKind>> = {
  tv: "television",
  fan: "fan",
  air_conditioner: "air-conditioner",
};

const AIR_MODES: readonly AirMode[] = ["cool", "dry", "fan_only", "auto"];

/** Fan rotation speed in turns per second. The fan has only on/off; a speed level is not a supported capability. */
export const FAN_TURNS_PER_SECOND = 2;

function capabilityValue(device: DeviceView, kind: CapabilityKind): unknown {
  const capability = device.capabilities.find((c) => c.kind === kind);
  return trusted(device, capability) ? capability.value : undefined;
}

function powerOf(device: DeviceView): ApplianceSwitch {
  const value = capabilityValue(device, "on_off");
  if (typeof value !== "boolean") return "unknown";
  return value ? "on" : "off";
}

function modeOf(device: DeviceView): AirMode | null {
  const value = capabilityValue(device, "hvac_mode");
  return typeof value === "string" && (AIR_MODES as readonly string[]).includes(value) ? (value as AirMode) : null;
}

/** Appliance state for every registered appliance binding. A binding with no device in the list is "unknown". */
export function applianceStates(devices: readonly DeviceView[], bindings: readonly LivingDeviceBinding[]): ApplianceState[] {
  const byId = new Map(devices.map((device) => [device.id, device]));
  return bindings.flatMap((binding) => {
    const kind = APPLIANCE_KIND_BY_TYPE[binding.type];
    if (kind === undefined) return [];
    const device = byId.get(binding.id);
    return [
      {
        deviceId: binding.id,
        roomId: binding.roomId,
        kind,
        at: binding.at,
        power: device ? powerOf(device) : "unknown",
        mode: device ? modeOf(device) : null,
      },
    ];
  });
}

/** Angle of a spinning fan after `deltaSeconds`. A fan that is not confirmed on keeps its angle. */
export function fanAngleAfter(angle: number, deltaSeconds: number, power: ApplianceSwitch): number {
  if (power !== "on") return angle;
  const turned = angle + deltaSeconds * FAN_TURNS_PER_SECOND * 2 * Math.PI;
  return turned % (2 * Math.PI);
}

/** True when the approved furniture already draws this room's air-conditioner body: its attachment names a drawn part
 *  instead of the device-marker placeholder. Otherwise the scene draws the body itself. */
export function furnitureDrawsBody(roomId: string, attachments: typeof FURNITURE_ATTACHMENTS = FURNITURE_ATTACHMENTS): boolean {
  return attachments.some((point) => point.kind === "air-conditioner" && point.roomId === roomId && point.visualRef !== DEVICE_MARKER_REF);
}
