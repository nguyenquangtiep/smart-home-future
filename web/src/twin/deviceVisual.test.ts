import { describe, expect, it } from "vitest";
import type { CapabilityView, DeviceView } from "../api/types";
import { deviceVisual, isLitLight } from "./deviceVisual";

function capability(overrides: Partial<CapabilityView> & Pick<CapabilityView, "kind">): CapabilityView {
  return {
    status: "confirmed",
    value: null,
    source: "reported",
    observed_at: null,
    pending_value: null,
    pending_command_id: null,
    quality_reason: null,
    ...overrides,
  };
}

function device(capabilities: CapabilityView[], connectivity: DeviceView["connectivity"] = "online"): DeviceView {
  return {
    id: "dev-test",
    name: "Test",
    type: "light",
    room_id: "room",
    manufacturer: "Sim",
    model: "Sim",
    gateway: "simulator",
    placement: null,
    connectivity,
    last_seen: null,
    capabilities,
  } as unknown as DeviceView;
}

describe("deviceVisual", () => {
  it("lights up only for a current, observed on state", () => {
    const on = device([capability({ kind: "on_off", value: true })]);
    expect(deviceVisual(on).lit).toBe(true);
  });

  it("does not light a stale or unknown reading", () => {
    expect(deviceVisual(device([capability({ kind: "on_off", value: true, status: "stale" })])).lit).toBe(false);
    expect(deviceVisual(device([capability({ kind: "on_off", value: true, status: "unknown" })])).lit).toBe(false);
  });

  it("shows the observed value while a command is pending, and marks it pending", () => {
    const pending = device([
      capability({ kind: "on_off", value: false, status: "pending", pending_value: true, pending_command_id: "c1" }),
    ]);
    const visual = deviceVisual(pending);
    expect(visual.lit).toBe(false);
    expect(visual.pending).toBe(true);
  });

  it("turns an offline device off visually", () => {
    expect(deviceVisual(device([capability({ kind: "on_off", value: true })], "offline")).lit).toBe(false);
  });

  it("maps brightness and curtain position from reported values", () => {
    const visual = deviceVisual(
      device([capability({ kind: "brightness", value: 40 }), capability({ kind: "position", value: 100 })]),
    );
    expect(visual.intensity).toBeCloseTo(0.4);
    expect(visual.curtainOpen).toBe(1);
  });

  it("maps lock states and leaves unknown lock states unknown", () => {
    expect(deviceVisual(device([capability({ kind: "lock", value: "locked" })])).lock).toBe("locked");
    expect(deviceVisual(device([capability({ kind: "lock", value: "unlocked" })])).lock).toBe("unlocked");
    expect(deviceVisual(device([capability({ kind: "lock", value: null })])).lock).toBe("unknown");
  });
});

describe("isLitLight", () => {
  it("is true only for a light whose observed state is on", () => {
    expect(isLitLight(device([capability({ kind: "on_off", value: true })]))).toBe(true);
    expect(isLitLight(device([capability({ kind: "on_off", value: false })]))).toBe(false);
  });

  it("is false for a non-light device even when its on state is true", () => {
    const plug = { ...device([capability({ kind: "on_off", value: true })]), type: "air_conditioner" } as DeviceView;
    expect(isLitLight(plug)).toBe(false);
  });

  it("is false for a light whose reading is stale", () => {
    expect(isLitLight(device([capability({ kind: "on_off", value: true, status: "stale" })]))).toBe(false);
  });
});
