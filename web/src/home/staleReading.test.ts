// M-01: a stale reading is the last value a device reported. It must never read as the present state, on a device card
// or in the home summary tiles. Current readings keep their plain wording.
import { describe, expect, it } from "vitest";
import type { CapabilityView, DeviceView } from "../api/types";
import { capabilityText, homeReading } from "./deviceView";
import { DISPLAY_STATUS_LABEL } from "./labels";

function capability(overrides: Partial<CapabilityView> & Pick<CapabilityView, "kind" | "value" | "status">): CapabilityView {
  return {
    source: "reported",
    observed_at: "2026-12-15T10:00:00Z",
    pending_value: null,
    pending_command_id: null,
    quality_reason: null,
    ...overrides,
  } as CapabilityView;
}

function sensor(id: string, capabilities: CapabilityView[]): DeviceView {
  return {
    id,
    name: id,
    type: "sensor",
    room_id: "room-living",
    manufacturer: "Simulator",
    model: "sim",
    gateway: "simulator",
    placement: null,
    connectivity: "online",
    last_seen: null,
    capabilities,
  } as DeviceView;
}

describe("stale readings are labelled as last known (M-01)", () => {
  it("writes a stale value as the last known one, and a current value plainly", () => {
    expect(capabilityText(capability({ kind: "temperature", value: 25, status: "stale" }))).toBe("Lần cuối 25°C");
    expect(capabilityText(capability({ kind: "temperature", value: 25, status: "confirmed" }))).toBe("25°C");
  });

  it("does the same for the home summary tile, so a stale temperature is not shown as current", () => {
    const devices = [sensor("stale-sensor", [capability({ kind: "temperature", value: 25, status: "stale" })])];
    expect(homeReading(devices, "temperature")).toBe("Lần cuối 25°C");
    const fresh = [sensor("fresh-sensor", [capability({ kind: "temperature", value: 26, status: "confirmed" })])];
    expect(homeReading(fresh, "temperature")).toBe("26°C");
  });

  it("uses a stale label that names the state instead of a bare 'Cũ'", () => {
    expect(DISPLAY_STATUS_LABEL.stale).toBe("Số liệu cũ");
  });

  it("keeps the 'nothing reported' case empty for the summary tile", () => {
    expect(homeReading([sensor("empty", [])], "temperature")).toBeNull();
  });
});
