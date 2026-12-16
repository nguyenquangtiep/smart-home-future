// The dashboard's "Cần chú ý" list. It reads backend data and adds no state of its own.

import type { CapabilityKind, DeviceView, Role } from "../api/types";
import { primaryCapability } from "./deviceView";

/** Readings the server removes from a guest's view (domain/capabilities.py GUEST_PRIVATE_KINDS). */
const GUEST_PRIVATE_KINDS: ReadonlySet<CapabilityKind> = new Set<CapabilityKind>(["lock", "occupancy"]);

export type AttentionItem =
  /** The lock's own fresh report says unlocked: "confirmed" for a real device, "simulated" for the simulator. */
  | { device: DeviceView; reason: "unlocked"; status: "confirmed" | "simulated" }
  | { device: DeviceView; reason: "offline" | "pending" | "stale" | "unknown" };

/**
 * Status of a lock whose fresh report says unlocked, or null. Only the lock capability's own report counts, and only
 * when it is fresh ("confirmed" or "simulated"): a pending command's target, a stale, unknown or offline reading and a
 * redacted view never count. A guest may not see lock state, so a guest gets null even if a view carries a reading.
 */
export function unlockedLockStatus(device: DeviceView, role: Role): "confirmed" | "simulated" | null {
  if (role === "guest" || device.connectivity === "offline") return null;
  const lock = device.capabilities.find((capability) => capability.kind === "lock");
  if (lock === undefined || lock.value !== "unlocked") return null;
  return lock.status === "confirmed" || lock.status === "simulated" ? lock.status : null;
}

/** Why a device needs a look for reasons other than an unlocked lock: offline, or a pending, stale or unknown reading. */
function readingReason(device: DeviceView, role: Role): "offline" | "pending" | "stale" | "unknown" | null {
  if (device.connectivity === "offline") return "offline";
  const main = primaryCapability(device);
  if (main === undefined) return null;
  // A guest's view has no private reading; one that arrives anyway (a fixture, a server fault) is not turned into an item.
  if (role === "guest" && GUEST_PRIVATE_KINDS.has(main.kind)) return null;
  return main.status === "pending" || main.status === "stale" || main.status === "unknown" ? main.status : null;
}

/**
 * Items of the attention list, one per device at most. Unlocked locks come first; the other items keep their order
 * and wording. A lock that is being locked again shows its pending item, not a second warning.
 */
export function attentionItems(devices: readonly DeviceView[], role: Role): AttentionItem[] {
  const unlocked: AttentionItem[] = [];
  const others: AttentionItem[] = [];
  for (const device of devices) {
    const lockStatus = unlockedLockStatus(device, role);
    if (lockStatus !== null) {
      unlocked.push({ device, reason: "unlocked", status: lockStatus });
      continue;
    }
    const reason = readingReason(device, role);
    if (reason !== null) others.push({ device, reason });
  }
  return [...unlocked, ...others];
}
