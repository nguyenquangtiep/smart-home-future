// M-04 on the client: a guest receives devices without door-lock or occupancy readings. The UI must show
// "nothing to show" for them, never a default "no data" or "unknown", and must keep the owner's view intact.
import { describe, expect, it } from "vitest";
import type { CapabilityView, DeviceView } from "../api/types";
import { applyMessage, createStreamCache } from "../realtime/streamCache";
import { NO_VISIBLE_READING, readingStatus, readingText } from "./deviceView";
import { deviceVisual } from "../twin/deviceVisual";

function capability(overrides: Partial<CapabilityView> & Pick<CapabilityView, "kind">): CapabilityView {
  return {
    status: "confirmed",
    value: null,
    source: "simulated",
    observed_at: "2026-12-15T10:00:00Z",
    pending_value: null,
    pending_command_id: null,
    quality_reason: null,
    ...overrides,
  } as CapabilityView;
}

function device(overrides: Partial<DeviceView> & Pick<DeviceView, "id" | "type" | "capabilities">): DeviceView {
  return {
    name: "Thiết bị",
    room_id: "room-living",
    manufacturer: "Simulator",
    model: "sim",
    gateway: "simulator",
    placement: { room_id: "room-living", position: [0, 1, 0.8], rotation_y_deg: 0 },
    connectivity: "online",
    last_seen: null,
    ...overrides,
  } as DeviceView;
}

// What the server sends a guest for the demo lock and occupancy sensor: identity and placement only.
const guestLock = device({ id: "dev-front-lock", type: "lock", name: "Khóa cửa chính", capabilities: [] });
const guestMotion = device({ id: "dev-living-motion", type: "sensor", name: "Cảm biến hiện diện", capabilities: [] });
const ownerLock = device({
  id: "dev-front-lock",
  type: "lock",
  name: "Khóa cửa chính",
  capabilities: [capability({ kind: "lock", value: "locked" })],
});

describe("guest device representation in the UI", () => {
  it("shows no reading and no status for a device with no visible reading, never a default unknown", () => {
    expect(readingText(guestLock)).toBe(NO_VISIBLE_READING);
    expect(readingStatus(guestLock)).toBeNull();
    expect(readingText(guestMotion)).toBe(NO_VISIBLE_READING);
    expect(NO_VISIBLE_READING).not.toMatch(/chưa|không rõ/i);
  });

  it("keeps the owner's reading and status unchanged", () => {
    expect(readingText(ownerLock)).toBe("Đã khóa");
    expect(readingStatus(ownerLock)).toBe("confirmed");
  });

  it("still shows an offline device as offline, even without a visible reading", () => {
    expect(readingStatus({ ...guestLock, connectivity: "offline" })).toBe("offline");
  });

  it("draws a lock without a lock reading as neutral hidden, not as an unknown state", () => {
    expect(deviceVisual(guestLock).lock).toBe("hidden");
    expect(deviceVisual(ownerLock).lock).toBe("locked");
    // A lock the owner can see but that has never reported is still "unknown", as before.
    expect(deviceVisual(device({ id: "d", type: "lock", capabilities: [capability({ kind: "lock", value: null })] })).lock).toBe("unknown");
  });

  it("accepts a guest snapshot without private readings through the stream reducer", () => {
    const snapshot = {
      schema_version: 1,
      type: "snapshot",
      home_id: "home-demo",
      stream_id: "11111111-1111-4111-8111-111111111111",
      seq: 4,
      emitted_at: "2026-12-15T10:00:00Z",
      data: { config_version: 1, generated_at: "2026-12-15T10:00:00Z", devices: [guestLock, guestMotion], active_commands: [], alerts: [] },
    };
    const { cache, result } = applyMessage(createStreamCache("home-demo"), snapshot);
    expect(result).toBe("snapshot");
    expect(Object.keys(cache.devices).sort()).toEqual(["dev-front-lock", "dev-living-motion"]);
    for (const view of Object.values(cache.devices)) {
      expect(view.capabilities.some((c) => c.kind === "lock" || c.kind === "occupancy")).toBe(false);
    }
  });
});
