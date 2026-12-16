// N-03: a guest's occupancy sensor has no reading, so its icon comes from the approved device name. The icon must
// keep the presence symbol without implying whether anyone is present.
import { Thermometer, Users } from "lucide-react";
import { describe, expect, it } from "vitest";
import type { CapabilityView, DeviceView } from "../api/types";
import { deviceIcon } from "./DeviceCard";

function sensor(name: string, capabilities: CapabilityView[]): DeviceView {
  return {
    id: "dev-test-sensor",
    name,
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

const occupancyCapability = {
  kind: "occupancy",
  status: "confirmed",
  value: true,
  source: "simulated",
  observed_at: null,
  pending_value: null,
  pending_command_id: null,
  quality_reason: null,
} as CapabilityView;

describe("deviceIcon for sensors (N-03)", () => {
  it("keeps the presence icon for a guest's redacted presence sensor, identified by its approved name", () => {
    expect(deviceIcon(sensor("Cảm biến hiện diện phòng khách", []))).toBe(Users);
  });

  it("does not change the icon for a guest sensor with an unrelated name", () => {
    expect(deviceIcon(sensor("Cảm biến phòng ngủ", []))).toBe(Thermometer);
  });

  it("keeps the owner's icon driven by the visible reading kind", () => {
    expect(deviceIcon(sensor("Cảm biến hiện diện phòng khách", [occupancyCapability]))).toBe(Users);
    const temperature = { ...occupancyCapability, kind: "temperature", value: 25 } as CapabilityView;
    expect(deviceIcon(sensor("Cảm biến phòng ngủ", [temperature]))).toBe(Thermometer);
  });
});
