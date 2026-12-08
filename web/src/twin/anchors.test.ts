import { describe, expect, it } from "vitest";
import type { DeviceView, HomeSummary } from "../api/types";
import { CUT_WALL_HEIGHT, WALL_HEIGHT } from "./layout";
import { visualAnchors, WATER_HEATER_HEIGHT } from "./anchors";

const ROOMS = [
  { id: "living", name: "Phòng khách", footprint: [0, 0, 6, 5] },
  { id: "bedroom", name: "Phòng ngủ", footprint: [6, 0, 4, 5] },
] as unknown as HomeSummary["rooms"];

function device(id: string, type: string, room: string, position: [number, number, number]): DeviceView {
  return { id, type, room_id: room, placement: { room_id: room, position } } as unknown as DeviceView;
}

describe("visualAnchors", () => {
  it("keeps every placed device and its room-plane position unchanged", () => {
    const devices = [
      device("ac", "air_conditioner", "living", [5.9, 2.4, 1.0]),
      device("heater", "water_heater", "bedroom", [9.5, 2.0, 4.8]),
      device("light", "light", "living", [3, 2.8, 2.5]),
    ];
    const anchors = visualAnchors(devices, ROOMS);
    expect(anchors.size).toBe(3);
    expect(anchors.get("ac")?.[0]).toBe(5.9);
    expect(anchors.get("ac")?.[2]).toBe(1.0);
    expect(anchors.get("heater")?.[0]).toBe(9.5);
    expect(anchors.get("heater")?.[2]).toBe(4.8);
  });

  it("lowers a wall-mounted device on a cut wall so its body stays below the wall top", () => {
    // Air conditioner on the living room wall that is cut in the cutaway (x = 6).
    const anchors = visualAnchors([device("ac", "air_conditioner", "living", [5.9, 2.4, 1.0])], ROOMS);
    expect(anchors.get("ac")?.[1]).toBeLessThan(CUT_WALL_HEIGHT);
  });

  it("keeps a wall-mounted device at its placed height on a tall back wall", () => {
    // Lock on the entrance wall (x = 0), which is a back wall and stays full height.
    const anchors = visualAnchors([device("lock", "lock", "living", [0, 1.0, 0.8])], ROOMS);
    expect(anchors.get("lock")?.[1]).toBe(1.0);
  });

  it("brings the water heater hotspot down to the tank instead of leaving it floating", () => {
    const anchors = visualAnchors([device("heater", "water_heater", "bedroom", [9.5, 2.0, 4.8])], ROOMS);
    expect(anchors.get("heater")?.[1]).toBeLessThanOrEqual(WATER_HEATER_HEIGHT + 0.3);
  });

  it("hangs ceiling lights below the wall top", () => {
    const anchors = visualAnchors([device("light", "light", "living", [3, 2.8, 2.5])], ROOMS);
    expect(anchors.get("light")?.[1]).toBeLessThan(WALL_HEIGHT);
  });
});
