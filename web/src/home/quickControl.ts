// Rules for one-tap switches on device cards and for the favourites list. Pure functions only:
// the server still decides every command (policy, role, confirmation). These rules only decide
// what the interface offers, so a risky or unavailable action is never a button.

import type { CapabilityView, DeviceView, Role } from "../api/types";
import { isControllable } from "./deviceView";

/**
 * Device types with a one-tap switch. Reversible and low risk: nothing physical moves and no
 * one has to be at the door. Locks, water heaters and curtains stay in the detail drawer.
 */
export const QUICK_TOGGLE_TYPES: ReadonlySet<string> = new Set(["light", "tv", "air_conditioner"]);

const DEFAULT_FAVORITE_LIMIT = 6;

/** The on/off capability a one-tap switch may send, or undefined when the switch must not be offered. */
export function quickToggleCapability(device: DeviceView, role: Role): CapabilityView | undefined {
  if (role === "guest" || !QUICK_TOGGLE_TYPES.has(device.type)) return undefined;
  const capability = device.capabilities.find((c) => c.kind === "on_off");
  if (capability === undefined || !isControllable(device, capability)) return undefined;
  if (capability.status === "pending") return undefined;
  return capability;
}

/** Favourites before anything is saved: the switchable devices, so the dashboard is useful at once. */
export function defaultFavorites(devices: DeviceView[]): string[] {
  return devices
    .filter((d) => QUICK_TOGGLE_TYPES.has(d.type))
    .map((d) => d.id)
    .slice(0, DEFAULT_FAVORITE_LIMIT);
}

/**
 * Reads the saved favourites for this home. Corrupt storage falls back to the defaults, and ids
 * of devices that no longer exist are dropped.
 */
export function resolveFavorites(stored: string | null, devices: DeviceView[]): string[] {
  if (stored === null) return defaultFavorites(devices);
  let parsed: unknown;
  try {
    parsed = JSON.parse(stored);
  } catch {
    return defaultFavorites(devices);
  }
  if (!Array.isArray(parsed) || !parsed.every((id) => typeof id === "string")) return defaultFavorites(devices);
  const known = new Set(devices.map((d) => d.id));
  return parsed.filter((id) => known.has(id));
}
