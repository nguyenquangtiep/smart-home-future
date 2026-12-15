// Maps verified DeviceView data to what the 3D model shows. Pure functions: no three.js here, so
// the rules are unit-tested. A pending or unverified value is never drawn as a finished state.

import type { CapabilityKind, CapabilityView, DeviceView } from "../api/types";

export interface DeviceVisual {
  /** Light is on in the observed state and the reading is current enough to trust. */
  lit: boolean;
  /** 0..1 from the reported brightness; 1 when brightness is unknown. */
  intensity: number;
  /** 0 = curtain closed, 1 = fully open (reported position). */
  curtainOpen: number;
  tvOn: boolean;
  acOn: boolean;
  heaterOn: boolean;
  /**
   * "hidden": the device has no lock reading at all (a guest never receives one). It is drawn neutral, not as
   * "unknown", so the 3D model does not suggest that the lock state is missing or unverified.
   */
  lock: "locked" | "unlocked" | "unknown" | "hidden";
  /** A command for this device is waiting for verification: draw the pending mark, not a result. */
  pending: boolean;
  offline: boolean;
}

function capability(device: DeviceView, kind: CapabilityKind): CapabilityView | undefined {
  return device.capabilities.find((c) => c.kind === kind);
}

/** A reading is trusted only when it has a value and is neither stale nor unknown. */
export function trusted(device: DeviceView, c: CapabilityView | undefined): c is CapabilityView {
  return c !== undefined && c.value !== null && c.status !== "stale" && c.status !== "unknown" && device.connectivity !== "offline";
}

function onState(device: DeviceView, kind: CapabilityKind = "on_off"): boolean {
  const c = capability(device, kind);
  return trusted(device, c) && c.value === true;
}

export function deviceVisual(device: DeviceView): DeviceVisual {
  const brightness = capability(device, "brightness");
  const position = capability(device, "position");
  const lock = capability(device, "lock");
  const lockValue = trusted(device, lock) ? lock.value : null;
  return {
    lit: onState(device),
    intensity: trusted(device, brightness) && typeof brightness.value === "number" ? brightness.value / 100 : 1,
    curtainOpen: trusted(device, position) && typeof position.value === "number" ? position.value / 100 : 0,
    tvOn: onState(device),
    acOn: onState(device),
    heaterOn: onState(device),
    lock: lock === undefined ? "hidden" : lockValue === "locked" || lockValue === "unlocked" ? lockValue : "unknown",
    pending: device.capabilities.some((c) => c.status === "pending"),
    offline: device.connectivity === "offline",
  };
}

/** A ceiling light the observed state reports as on. The 3D model and the 2D plan both draw this state. */
export function isLitLight(device: DeviceView): boolean {
  return device.type === "light" && deviceVisual(device).lit;
}
