import { describe, expect, it } from "vitest";
import { houseBounds, poseFor, type Footprint } from "./cameraViews";

const HOUSE: Footprint[] = [
  [0, 0, 6, 5],
  [6, 0, 4, 5],
];

describe("cameraViews", () => {
  it("bounds the whole house from the room footprints", () => {
    expect(houseBounds(HOUSE)).toEqual({ minX: 0, maxX: 10, minZ: 0, maxZ: 5 });
  });

  it("fit view aims at the centre and sits above the floor", () => {
    const pose = poseFor({ kind: "fit" }, houseBounds(HOUSE), 1.5);
    expect(pose.target[0]).toBe(5);
    expect(pose.target[2]).toBe(2.5);
    expect(pose.position[1]).toBeGreaterThan(pose.target[1]);
  });

  it("top view looks almost straight down", () => {
    const pose = poseFor({ kind: "top" }, houseBounds(HOUSE), 1.5);
    const horizontal = Math.hypot(pose.position[0] - pose.target[0], pose.position[2] - pose.target[2]);
    expect(pose.position[1] - pose.target[1]).toBeGreaterThan(horizontal * 10);
  });

  it("room focus aims at the room centre and is closer than the fit view", () => {
    const bounds = houseBounds(HOUSE);
    const fit = poseFor({ kind: "fit" }, bounds, 1.5);
    const room = poseFor({ kind: "room", footprint: [6, 0, 4, 5] }, bounds, 1.5);
    expect(room.target[0]).toBe(8);
    expect(room.target[2]).toBe(2.5);
    const dist = (p: typeof fit) => Math.hypot(...p.position.map((v, i) => v - p.target[i]!));
    expect(dist(room)).toBeLessThan(dist(fit));
  });

  it("moves the camera back on a narrow portrait canvas so the whole house still fits", () => {
    const bounds = houseBounds(HOUSE);
    const wide = poseFor({ kind: "fit" }, bounds, 1.6);
    const portrait = poseFor({ kind: "fit" }, bounds, 0.74);
    const dist = (p: typeof wide) => Math.hypot(...p.position.map((v, i) => v - p.target[i]!));
    expect(dist(portrait)).toBeGreaterThan(dist(wide));
  });
});
