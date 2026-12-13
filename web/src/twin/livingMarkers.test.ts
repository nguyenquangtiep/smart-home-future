import { describe, expect, it } from "vitest";
import { LIVING_HOME, floorElevationOfRoom } from "./houseModel";
import contract from "./livingHomeContract.json";
import { markerScenePosition, type SceneMarker } from "./livingMarkers";

const UPPER_FLOOR_ELEVATION = 3.2;

function markerAt(roomId: string, at: [number, number, number], deviceId = "test-device"): SceneMarker {
  return { deviceId, roomId, at, label: "Thiết bị kiểm thử", state: "confirmed", stateLabel: "Đã xác nhận (mô phỏng)", valueLabel: "Bật" };
}

describe("floor elevation of a room", () => {
  it("returns the canonical elevation of the floor that holds the room", () => {
    expect(floorElevationOfRoom(LIVING_HOME, "lh-living")).toBe(0);
    expect(floorElevationOfRoom(LIVING_HOME, "lh-study")).toBe(UPPER_FLOOR_ELEVATION);
  });

  it("returns 0 for a room that the house does not define", () => {
    expect(floorElevationOfRoom(LIVING_HOME, "lh-missing")).toBe(0);
  });
});

describe("marker scene position", () => {
  it("keeps a ground-floor marker where the contract places it", () => {
    expect(markerScenePosition(LIVING_HOME, markerAt("lh-living", [7.83, 1.3, 3.6]))).toEqual([7.83, 1.3, 3.6]);
  });

  it("raises an upper-floor marker by the floor elevation, so it sits in the room air", () => {
    const fan = markerScenePosition(LIVING_HOME, markerAt("lh-study", [10.0, 2.55, 7.0]));
    expect(fan).toEqual([10.0, 2.55 + UPPER_FLOOR_ELEVATION, 7.0]);
    expect(fan[1]).toBeGreaterThan(UPPER_FLOOR_ELEVATION);
  });

  it("never changes the horizontal position", () => {
    const [x, , z] = markerScenePosition(LIVING_HOME, markerAt("lh-master", [5.85, 2.35, 3.8]));
    expect([x, z]).toEqual([5.85, 3.8]);
  });

  it("keeps every contract device above the floor it stands on", () => {
    // Heights in the contract are relative to the floor. A scene height at or below the floor means a marker is hidden
    // under a slab, which is the defect this module fixes.
    for (const device of contract.devices) {
      const marker = markerAt(device.roomId, device.at as [number, number, number], device.id);
      const [, y] = markerScenePosition(LIVING_HOME, marker);
      const floor = floorElevationOfRoom(LIVING_HOME, device.roomId);
      expect(y, device.id).toBeGreaterThan(floor);
    }
  });

  it("places each upper-floor contract device at the same height as its relative value plus the floor", () => {
    const upper = contract.devices.filter((device) => floorElevationOfRoom(LIVING_HOME, device.roomId) === UPPER_FLOOR_ELEVATION);
    const upperIds = upper.map((device) => device.id);
    expect(upperIds).toEqual(expect.arrayContaining(["lh-ac-master", "lh-fan-study"]));
    for (const device of upper) {
      const relative = device.at as [number, number, number];
      const [, y] = markerScenePosition(LIVING_HOME, markerAt(device.roomId, relative, device.id));
      expect(y).toBeCloseTo(relative[1] + UPPER_FLOOR_ELEVATION, 6);
    }
  });
});
