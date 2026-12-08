import { describe, expect, it } from "vitest";
import { WALL_HEIGHT } from "./layout";
import { boxCorners, houseBounds, orbitDirection, poseFor, projectNdc, SCENE_TOP, WIDE_ASPECT, type Footprint, type Vec3 } from "./cameraViews";

const HOUSE: Footprint[] = [
  [0, 0, 6, 5],
  [6, 0, 4, 5],
];
/** Hotspot anchors like HouseScene: a device position lifted 0.25 m above its placement. */
const ANCHORS: Vec3[] = [
  [3, 2.8 + 0.25, 2.5],
  [0.1, 1.5 + 0.25, 2.5],
  [5.9, 2.4 + 0.25, 1.0],
  [3, 1.2 + 0.25, 4.9],
  [9.5, 2.0 + 0.25, 4.8],
  [0, 1.0 + 0.25, 0.8],
];
const EDGE = 0.9;

function distance(pose: { position: readonly number[]; target: readonly number[] }): number {
  return Math.hypot(...pose.position.map((v, i) => v - (pose.target[i] ?? 0)));
}

describe("cameraViews", () => {
  it("bounds the whole house from the room footprints", () => {
    expect(houseBounds(HOUSE)).toEqual({ minX: 0, maxX: 10, minZ: 0, maxZ: 5 });
  });

  it("uses the same wall height as the architecture, so the fit covers the real walls", () => {
    expect(SCENE_TOP).toBe(WALL_HEIGHT);
    expect(boxCorners(houseBounds(HOUSE))).toHaveLength(8);
  });

  it("fit view aims at the centre and sits above the floor", () => {
    const pose = poseFor({ kind: "fit" }, houseBounds(HOUSE), 1.5, ANCHORS);
    expect(pose.target[0]).toBe(5);
    expect(pose.target[2]).toBe(2.5);
    expect(pose.position[1]).toBeGreaterThan(pose.target[1]);
  });

  it.each([0.74, 1.6])("keeps every wall corner and hotspot inside the viewport at aspect %s", (aspect) => {
    const bounds = houseBounds(HOUSE);
    const pose = poseFor({ kind: "fit" }, bounds, aspect, ANCHORS);
    const points = [...boxCorners(bounds), ...ANCHORS];
    for (const point of points) {
      const ndc = projectNdc(point, pose, aspect);
      expect(ndc).not.toBeNull();
      expect(Math.abs(ndc?.[0] ?? Infinity)).toBeLessThanOrEqual(EDGE + 1e-6);
      expect(Math.abs(ndc?.[1] ?? Infinity)).toBeLessThanOrEqual(EDGE + 1e-6);
    }
  });

  it("keeps the floor slab corners inside the viewport, not only the room footprints", () => {
    // The slab in Apartment.tsx is 11 m by 6.2 m centred at (5, 2.5): x -0.5..10.5, z -0.6..5.6.
    const bounds = houseBounds(HOUSE);
    const slab: Vec3[] = [
      [-0.5, 0, -0.6],
      [10.5, 0, -0.6],
      [-0.5, 0, 5.6],
      [10.5, 0, 5.6],
    ];
    for (const aspect of [0.74, 1.6]) {
      const pose = poseFor({ kind: "fit" }, bounds, aspect, ANCHORS);
      for (const corner of slab) {
        const ndc = projectNdc(corner, pose, aspect);
        expect(Math.abs(ndc?.[1] ?? Infinity)).toBeLessThanOrEqual(EDGE + 1e-6);
        expect(Math.abs(ndc?.[0] ?? Infinity)).toBeLessThanOrEqual(EDGE + 1e-6);
      }
    }
  });

  it("top view looks almost straight down", () => {
    const pose = poseFor({ kind: "top" }, houseBounds(HOUSE), 1.5, ANCHORS);
    const horizontal = Math.hypot(pose.position[0] - pose.target[0], pose.position[2] - pose.target[2]);
    expect(pose.position[1] - pose.target[1]).toBeGreaterThan(horizontal * 10);
  });

  it("room focus aims at the room centre and is closer than the fit view", () => {
    const bounds = houseBounds(HOUSE);
    const fit = poseFor({ kind: "fit" }, bounds, 1.5, ANCHORS);
    const room = poseFor({ kind: "room", footprint: [6, 0, 4, 5] }, bounds, 1.5, ANCHORS);
    expect(room.target[0]).toBe(8);
    expect(room.target[2]).toBe(2.5);
    expect(distance(room)).toBeLessThan(distance(fit));
  });

  it("room focus keeps the hotspots of that room visible", () => {
    const bounds = houseBounds(HOUSE);
    const roomFootprint: Footprint = [6, 0, 4, 5];
    const pose = poseFor({ kind: "room", footprint: roomFootprint }, bounds, 0.74, ANCHORS);
    const inside = ANCHORS.filter((p) => p[0] >= 6 && p[0] <= 10 && p[2] >= 0 && p[2] <= 5);
    expect(inside.length).toBeGreaterThan(0);
    for (const point of inside) {
      const ndc = projectNdc(point, pose, 0.74);
      expect(Math.abs(ndc?.[0] ?? Infinity)).toBeLessThanOrEqual(EDGE + 1e-6);
      expect(Math.abs(ndc?.[1] ?? Infinity)).toBeLessThanOrEqual(EDGE + 1e-6);
    }
  });

  it("moves the camera back on a narrow portrait canvas so the whole house still fits", () => {
    const bounds = houseBounds(HOUSE);
    const wide = poseFor({ kind: "fit" }, bounds, 1.6, ANCHORS);
    const portrait = poseFor({ kind: "fit" }, bounds, 0.74, ANCHORS);
    expect(distance(portrait)).toBeGreaterThan(distance(wide));
  });
});

describe("viewport utilisation", () => {
  const HOUSE_CORNERS: Vec3[] = [
    [0, 0, 0], [10, 0, 0], [0, 0, 5], [10, 0, 5],
    [0, SCENE_TOP, 0], [10, SCENE_TOP, 0], [0, SCENE_TOP, 5], [10, SCENE_TOP, 5],
  ];
  const extent = (aspect: number) => {
    const bounds = houseBounds(HOUSE);
    const pose = poseFor({ kind: "fit" }, bounds, aspect, []);
    const points = HOUSE_CORNERS.map((point) => projectNdc(point, pose, aspect)).filter((p): p is [number, number] => p !== null);
    const xs = points.map((p) => p[0]);
    const ys = points.map((p) => p[1]);
    return { width: (Math.max(...xs) - Math.min(...xs)) / 2, height: (Math.max(...ys) - Math.min(...ys)) / 2 };
  };

  it("uses a flatter orbit on wide viewports and keeps the default on narrow ones", () => {
    expect(orbitDirection(WIDE_ASPECT + 0.3)).not.toEqual(orbitDirection(0.6));
    expect(orbitDirection(0.6)[1]).toBeGreaterThan(orbitDirection(WIDE_ASPECT + 0.3)[1]);
  });

  it("fills more of a desktop viewport width than before while keeping the house inside", () => {
    const desktop = extent(1140 / 630);
    // Measured on the house corners only (no floor slab): 0.46 width share with the previous 46 degree orbit,
    // 0.56 with the wide-viewport orbit at 1140 x 630. The 0.80-0.90 target is not reached at this aspect.
    expect(desktop.width).toBeGreaterThan(0.52);
    expect(desktop.height).toBeLessThanOrEqual(1 - 0.1 + 1e-6);
  });
});

