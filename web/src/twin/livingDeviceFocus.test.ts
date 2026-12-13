import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { HOUSE_FURNITURE, floorElevation } from "./livingFurnishing";
import { deviceFocusPose } from "./livingRoomCamera";
import { markerScenePosition } from "./livingMarkers";
import { WALL_THICKNESS } from "./layout";
import contract from "./livingHomeContract.json";

const INSET = WALL_THICKNESS;

function room(id: string) {
  const found = LIVING_HOME.rooms.find((r) => r.id === id);
  if (found === undefined) throw new Error(`missing room ${id}`);
  return found;
}

describe("device focus pose", () => {
  it("puts the master-bedroom air conditioner in view from inside its room, on the upper floor", () => {
    const scene = markerScenePosition(LIVING_HOME, { roomId: "lh-master", at: [5.85, 2.35, 3.8] });
    const pose = deviceFocusPose(LIVING_HOME, "lh-master", scene, HOUSE_FURNITURE);
    expect(pose).not.toBeNull();
    if (pose === null) return;
    const [x, y, z] = pose.position;
    const masterRoom = room("lh-master");
    const [rx, rz, rw, rd] = masterRoom.footprint;
    // The camera stands west of the unit (inward from the east wall), inside the room and at eye height on its floor.
    expect(x).toBeLessThan(5.85 - 1);
    expect(x).toBeGreaterThan(rx + INSET);
    expect(x).toBeLessThan(rx + rw - INSET);
    expect(z).toBeGreaterThan(rz + INSET);
    expect(z).toBeLessThan(rz + rd - INSET);
    expect(y).toBeCloseTo(floorElevation(LIVING_HOME, masterRoom.floorId) + 1.5, 6);
    expect(pose.target).toEqual(scene);
  });

  it("keeps the camera inside the room for every contract device in an interior room", () => {
    for (const device of contract.devices) {
      const def = room(device.roomId);
      if (def.kind !== "interior") continue;
      const scene = markerScenePosition(LIVING_HOME, { roomId: device.roomId, at: device.at as [number, number, number] });
      const pose = deviceFocusPose(LIVING_HOME, device.roomId, scene, HOUSE_FURNITURE);
      if (pose === null) continue;
      const [x, , z] = pose.position;
      const [rx, rz, rw, rd] = def.footprint;
      expect(x, device.id).toBeGreaterThan(rx);
      expect(x, device.id).toBeLessThan(rx + rw);
      expect(z, device.id).toBeGreaterThan(rz);
      expect(z, device.id).toBeLessThan(rz + rd);
    }
  });

  it("returns null for a point outside the room", () => {
    expect(deviceFocusPose(LIVING_HOME, "lh-master", [50, 3.2, 50], HOUSE_FURNITURE)).toBeNull();
  });
});
