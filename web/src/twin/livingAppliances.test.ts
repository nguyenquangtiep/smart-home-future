import { describe, expect, it } from "vitest";
import type { CapabilityView, DeviceView } from "../api/types";
import type { LivingDeviceBinding } from "./livingDevices";
import { applianceStates, fanAngleAfter, FAN_TURNS_PER_SECOND, furnitureDrawsBody } from "./livingAppliances";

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

function device(id: string, type: string, capabilities: CapabilityView[], connectivity: DeviceView["connectivity"] = "online"): DeviceView {
  return {
    id,
    name: id,
    type,
    room_id: "lh-living",
    manufacturer: "Sim",
    model: "Sim",
    gateway: "simulator",
    placement: null,
    connectivity,
    last_seen: null,
    capabilities,
  } as unknown as DeviceView;
}

function binding(id: string, type: string, roomId = "lh-living"): LivingDeviceBinding {
  return { id, roomId, name: id, type, capabilities: [], attachments: [], at: [1, 1, 1] };
}

const TV = binding("lh-tv-living", "tv");
const FAN = binding("lh-fan-study", "fan", "lh-study");
const AC = binding("lh-ac-living", "air_conditioner");
const LIGHT = binding("lh-light-living-ceiling", "light");

describe("applianceStates", () => {
  it("reports a confirmed on and off power state for the television and the fan", () => {
    const devices = [
      device("lh-tv-living", "tv", [capability({ kind: "on_off", value: true })]),
      device("lh-fan-study", "fan", [capability({ kind: "on_off", value: false })]),
    ];
    const states = applianceStates(devices, [TV, FAN]);
    expect(states.map((s) => [s.deviceId, s.kind, s.power])).toEqual([
      ["lh-tv-living", "television", "on"],
      ["lh-fan-study", "fan", "off"],
    ]);
  });

  it("treats a stale, unknown or offline reading as unknown and never as off", () => {
    const stale = device("lh-tv-living", "tv", [capability({ kind: "on_off", value: false, status: "stale" })]);
    const unknown = device("lh-fan-study", "fan", [capability({ kind: "on_off", value: null, status: "unknown" })]);
    const offline = device("lh-ac-living", "air_conditioner", [capability({ kind: "on_off", value: true })], "offline");
    const states = applianceStates([stale, unknown, offline], [TV, FAN, AC]);
    expect(states.map((s) => s.power)).toEqual(["unknown", "unknown", "unknown"]);
  });

  it("reports unknown when the device is not in the list", () => {
    expect(applianceStates([], [TV])[0]?.power).toBe("unknown");
  });

  it("reads the confirmed air-conditioner mode and ignores an unsupported value", () => {
    const cool = device("lh-ac-living", "air_conditioner", [capability({ kind: "on_off", value: true }), capability({ kind: "hvac_mode", value: "cool" })]);
    const heat = device("lh-ac-living", "air_conditioner", [capability({ kind: "hvac_mode", value: "heat" })]);
    expect(applianceStates([cool], [AC])[0]?.mode).toBe("cool");
    expect(applianceStates([heat], [AC])[0]?.mode).toBeNull();
  });

  it("shows only a confirmed or simulated value as the power, for every display status the backend reports", () => {
    // The backend DisplayStatus set (domain/state.py). Command outcomes such as denied, failed or unverified are not
    // capability statuses: they appear as markers, and the capability value they leave behind is the last confirmed one.
    const cases: [CapabilityView["status"], boolean | null, "on" | "off" | "unknown"][] = [
      ["confirmed", true, "on"],
      ["simulated", true, "on"],
      ["pending", false, "off"],
      ["stale", true, "unknown"],
      ["unknown", null, "unknown"],
      ["offline", true, "unknown"],
    ];
    for (const [status, value, expected] of cases) {
      const d = device("lh-tv-living", "tv", [capability({ kind: "on_off", value, status })], status === "offline" ? "offline" : "online");
      expect(applianceStates([d], [TV])[0]?.power, status).toBe(expected);
    }
  });

  it("never lets a pending value stand in for the confirmed power", () => {
    const pendingOn = device("lh-tv-living", "tv", [capability({ kind: "on_off", value: false, status: "pending", pending_value: "true", pending_command_id: "cmd-2" })]);
    expect(applianceStates([pendingOn], [TV])[0]?.power).not.toBe("on");
  });

  it("keeps the last confirmed power while a command is pending", () => {
    const pending = device("lh-tv-living", "tv", [capability({ kind: "on_off", value: false, status: "pending", pending_value: "true", pending_command_id: "cmd-1" })]);
    expect(applianceStates([pending], [TV])[0]?.power).toBe("off");
  });

  it("skips bindings that are not appliances", () => {
    expect(applianceStates([], [LIGHT, TV]).map((s) => s.deviceId)).toEqual(["lh-tv-living"]);
  });
});

describe("fanAngleAfter", () => {
  it("keeps the angle of a fan that is not confirmed on", () => {
    expect(fanAngleAfter(1.2, 0.5, "off")).toBe(1.2);
    expect(fanAngleAfter(1.2, 0.5, "unknown")).toBe(1.2);
  });

  it("advances a confirmed-on fan by the configured turn rate and wraps at a full turn", () => {
    const quarter = fanAngleAfter(0, 0.25 / FAN_TURNS_PER_SECOND, "on");
    expect(quarter).toBeCloseTo(Math.PI / 2, 9);
    const wrapped = fanAngleAfter(2 * Math.PI - 0.1, 0.2, "on");
    expect(wrapped).toBeGreaterThanOrEqual(0);
    expect(wrapped).toBeLessThan(2 * Math.PI);
  });
});

describe("furnitureDrawsBody", () => {
  it("reports the approved living-room unit as already drawn by its furniture part", () => {
    expect(furnitureDrawsBody("lh-living")).toBe(true);
  });

  it("reports the master-bedroom unit as not drawn, so the scene draws its body", () => {
    expect(furnitureDrawsBody("lh-master")).toBe(false);
  });

  it("reports a room with no air conditioner as not drawn", () => {
    expect(furnitureDrawsBody("lh-study")).toBe(false);
  });
});
