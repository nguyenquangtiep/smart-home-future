import { describe, expect, it } from "vitest";
import { blocksRoomView, CUTAWAY_RADIUS, distanceToWall, hiddenByCutaway } from "./livingCutaway";

const northWall = { along: "x" as const, line: 0, from: 0, to: 4 };
const eastWall = { along: "z" as const, line: 4, from: 0, to: 4 };

describe("distanceToWall", () => {
  it("measures perpendicular distance to the middle of a wall", () => {
    expect(distanceToWall(northWall, { x: 2, z: 1 })).toBeCloseTo(1, 9);
  });

  it("measures to the nearest end when the point is beyond the wall's length", () => {
    expect(distanceToWall(northWall, { x: 5, z: 0 })).toBeCloseTo(1, 9);
    expect(distanceToWall(eastWall, { x: 4, z: -2 })).toBeCloseTo(2, 9);
  });

  it("handles walls that run along z", () => {
    expect(distanceToWall(eastWall, { x: 2.5, z: 2 })).toBeCloseTo(1.5, 9);
  });

  it("returns the point distance for a zero-length piece", () => {
    expect(distanceToWall({ along: "x", line: 0, from: 1, to: 1 }, { x: 4, z: 0 })).toBeCloseTo(3, 9);
  });
});

describe("hiddenByCutaway", () => {
  it("hides nothing without an inspection camera", () => {
    expect(hiddenByCutaway(northWall, null)).toBe(false);
  });

  it("hides a wall that stands within the radius of the camera", () => {
    expect(hiddenByCutaway(northWall, { x: 2, z: 0.6 })).toBe(true);
  });

  it("keeps a wall that stands beyond the radius", () => {
    expect(hiddenByCutaway(northWall, { x: 2, z: 2 })).toBe(false);
  });

  it("uses the documented default radius, and a caller can override it", () => {
    const point = { x: 2, z: CUTAWAY_RADIUS - 0.01 };
    expect(hiddenByCutaway(northWall, point)).toBe(true);
    expect(hiddenByCutaway(northWall, point, 0.5)).toBe(false);
  });
});

describe("blocksRoomView", () => {
  // A 3 m square room: the camera stands near the north-east corner and looks towards the south-west corner.
  const view = { roomId: "lh-small", camera: { x: 2.4, z: 2.4 }, target: { x: 1.5, z: 1.5 } };
  const farWall = { along: "z" as const, line: 0.07, from: 0.07, to: 2.9, roomId: "lh-small" };

  it("hides a wall of the inspected room that fills the view cone", () => {
    expect(blocksRoomView({ ...farWall, from: 0.07, to: 2.9 }, view)).toBe(true);
  });

  it("keeps walls of other rooms and the outside", () => {
    expect(blocksRoomView({ ...farWall, roomId: "lh-hall" }, view)).toBe(false);
    expect(blocksRoomView({ ...farWall, roomId: null }, view)).toBe(false);
  });

  it("keeps a wall of the inspected room that lies behind the camera", () => {
    const behind = { along: "x" as const, line: 5, from: 0, to: 1, roomId: "lh-small" };
    expect(blocksRoomView(behind, view)).toBe(false);
  });

  it("keeps a wall of the inspected room that is farther than the cone's distance limit", () => {
    const distant = { along: "x" as const, line: -9, from: -20, to: -10, roomId: "lh-small" };
    expect(blocksRoomView(distant, view)).toBe(false);
  });
});

describe("wall carrying the look-at point", () => {
  it("keeps the wall that a device focus looks at, even when it is in the view cone", () => {
    // Camera 2 m west of an east wall at x = 6, looking at a device on that wall (z = 3.8).
    const view = { roomId: "lh-test", camera: { x: 4, z: 3.8 }, target: { x: 5.95, z: 3.8 } };
    const wall = { along: "z" as const, line: 6, from: 2.95, to: 5, roomId: "lh-test" };
    expect(blocksRoomView(wall, view)).toBe(false);
  });

  it("still hides a wall that lies between the camera and the target", () => {
    const view = { roomId: "lh-test", camera: { x: 1, z: 3.8 }, target: { x: 5.95, z: 3.8 } };
    const partition = { along: "z" as const, line: 3, from: 3, to: 5, roomId: "lh-test" };
    expect(blocksRoomView(partition, view)).toBe(true);
  });
});
