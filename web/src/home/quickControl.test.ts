import { describe, expect, it } from "vitest";
import type { CapabilityView, DeviceView } from "../api/types";
import { defaultFavorites, quickToggleCapability, resolveFavorites } from "./quickControl";

function capability(overrides: Partial<CapabilityView> & Pick<CapabilityView, "kind">): CapabilityView {
  return {
    status: "simulated",
    value: false,
    source: "reported",
    observed_at: null,
    pending_value: null,
    pending_command_id: null,
    quality_reason: null,
    ...overrides,
  };
}

function device(id: string, type: string, capabilities: CapabilityView[], connectivity: DeviceView["connectivity"] = "online"): DeviceView {
  return { id, name: id, type, room_id: "room", connectivity, placement: null, capabilities } as unknown as DeviceView;
}

const light = device("light", "light", [capability({ kind: "on_off" })]);

describe("quickToggleCapability", () => {
  it("offers a switch to an owner or member for a low-risk device", () => {
    expect(quickToggleCapability(light, "owner")?.kind).toBe("on_off");
    expect(quickToggleCapability(light, "member")?.kind).toBe("on_off");
  });

  it("never offers a switch to a guest", () => {
    expect(quickToggleCapability(light, "guest")).toBeUndefined();
  });

  it("never offers a one-tap switch for a lock or a water heater", () => {
    const lock = device("lock", "lock", [capability({ kind: "on_off" })]);
    const heater = device("heater", "water_heater", [capability({ kind: "on_off" })]);
    expect(quickToggleCapability(lock, "owner")).toBeUndefined();
    expect(quickToggleCapability(heater, "owner")).toBeUndefined();
  });

  it("hides the switch while a command is pending or the device is offline", () => {
    const pending = device("p", "light", [capability({ kind: "on_off", status: "pending" })]);
    const offline = device("o", "light", [capability({ kind: "on_off" })], "offline");
    expect(quickToggleCapability(pending, "owner")).toBeUndefined();
    expect(quickToggleCapability(offline, "owner")).toBeUndefined();
  });
});

describe("favourites", () => {
  const devices = [light, device("ac", "air_conditioner", [capability({ kind: "on_off" })]), device("sensor", "sensor", [])];

  it("defaults to the switchable devices", () => {
    expect(defaultFavorites(devices)).toEqual(["light", "ac"]);
  });

  it("falls back to the defaults when the saved value is corrupt", () => {
    expect(resolveFavorites("{not json", devices)).toEqual(["light", "ac"]);
    expect(resolveFavorites('{"a":1}', devices)).toEqual(["light", "ac"]);
    expect(resolveFavorites('[1,2]', devices)).toEqual(["light", "ac"]);
  });

  it("drops ids of devices that no longer exist", () => {
    expect(resolveFavorites(JSON.stringify(["ac", "gone"]), devices)).toEqual(["ac"]);
  });

  it("keeps an empty saved list empty", () => {
    expect(resolveFavorites("[]", devices)).toEqual([]);
  });
});
