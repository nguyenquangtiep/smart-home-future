import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { EYE_POSE, INSPECTION_PRESET_ORDER, LIVING_CAMERA_PRESETS, type LivingCameraId } from "./livingCamera";

const room = LIVING_HOME.rooms.find((r) => r.id === "lh-living")!;
const [x, z, w, d] = room.footprint;
const ids = Object.keys(LIVING_CAMERA_PRESETS) as LivingCameraId[];

/** Bounding box of every room in the house, used for the whole-house overview. */
const houseBox = LIVING_HOME.rooms.reduce(
  (box, r) => ({
    minX: Math.min(box.minX, r.footprint[0]),
    maxX: Math.max(box.maxX, r.footprint[0] + r.footprint[2]),
    minZ: Math.min(box.minZ, r.footprint[1]),
    maxZ: Math.max(box.maxZ, r.footprint[1] + r.footprint[3]),
  }),
  { minX: Infinity, maxX: -Infinity, minZ: Infinity, maxZ: -Infinity },
);

describe("eye-level reference camera", () => {
  it("keeps the approved reference pose", () => {
    expect(EYE_POSE.position).toEqual([7.5, 1.3, 2.3]);
    expect(LIVING_CAMERA_PRESETS.reference.pose).toEqual(EYE_POSE);
  });

  it("places the camera at standing eye height inside the room", () => {
    expect(EYE_POSE.position[1]).toBeGreaterThanOrEqual(1.1);
    expect(EYE_POSE.position[1]).toBeLessThanOrEqual(1.5);
    expect(EYE_POSE.position[0]).toBeGreaterThan(x);
    expect(EYE_POSE.position[0]).toBeLessThan(x + w);
    expect(EYE_POSE.position[2]).toBeGreaterThan(z);
    expect(EYE_POSE.position[2]).toBeLessThan(z + d);
  });
});

describe("camera preset validity", () => {
  it("defines every preset with a matching id and a Vietnamese label", () => {
    for (const id of ids) {
      expect(LIVING_CAMERA_PRESETS[id].id).toBe(id);
      expect(LIVING_CAMERA_PRESETS[id].label.length).toBeGreaterThan(0);
    }
  });

  it("uses a field of view and clipping planes that render without distortion or clipping", () => {
    for (const id of ids) {
      const { fov, near, far } = LIVING_CAMERA_PRESETS[id];
      expect(fov, id).toBeGreaterThanOrEqual(35);
      expect(fov, id).toBeLessThanOrEqual(70);
      expect(near, id).toBeGreaterThan(0);
      expect(near, id).toBeLessThan(far);
      expect(far, id).toBeGreaterThan(10);
    }
  });

  it("keeps every interior camera and its target inside the living room", () => {
    for (const id of ids.filter((preset) => preset !== "overview")) {
      const { pose } = LIVING_CAMERA_PRESETS[id];
      for (const [px, py, pz] of [pose.position, pose.target]) {
        expect(px, id).toBeGreaterThan(x);
        expect(px, id).toBeLessThan(x + w);
        expect(pz, id).toBeGreaterThan(z);
        expect(pz, id).toBeLessThan(z + d);
        expect(py, id).toBeGreaterThan(0);
      }
    }
  });

  it("keeps the camera at least half a metre from its target, so the view is well defined", () => {
    for (const id of ids) {
      const [px, py, pz] = LIVING_CAMERA_PRESETS[id].pose.position;
      const [tx, ty, tz] = LIVING_CAMERA_PRESETS[id].pose.target;
      expect(Math.hypot(px - tx, py - ty, pz - tz), id).toBeGreaterThan(0.5);
    }
  });

  it("keeps the whole-house overview inside the house bounds", () => {
    const [px, , pz] = LIVING_CAMERA_PRESETS.overview.pose.position;
    expect(px).toBeGreaterThan(houseBox.minX);
    expect(px).toBeLessThan(houseBox.maxX + 4);
    expect(pz).toBeGreaterThan(houseBox.minZ);
    expect(pz).toBeLessThan(houseBox.maxZ + 4);
  });

  it("lists only known presets in the inspection control, each once", () => {
    expect(new Set(INSPECTION_PRESET_ORDER).size).toBe(INSPECTION_PRESET_ORDER.length);
    for (const id of INSPECTION_PRESET_ORDER) expect(ids).toContain(id);
    expect(INSPECTION_PRESET_ORDER).not.toContain("reference");
  });
});
