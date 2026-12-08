// Camera poses derived from the backend room footprints. Nothing here is hard-coded to the demo
// layout: a different home with other footprints fits the same way.

export type Footprint = readonly [number, number, number, number];

export interface HouseBounds {
  minX: number;
  maxX: number;
  minZ: number;
  maxZ: number;
}

export type CameraView = { kind: "fit" } | { kind: "top" } | { kind: "room"; footprint: Footprint };

export interface CameraPose {
  position: [number, number, number];
  target: [number, number, number];
}

const AZIMUTH = 0.75; // radians around the vertical axis, a three-quarter view
const ELEVATION = 0.8; // radians above the floor, about 46 degrees
const FOCUS_HEIGHT = 1.0; // metres: aim at furniture height, not the floor

export function houseBounds(footprints: readonly Footprint[]): HouseBounds {
  if (footprints.length === 0) return { minX: 0, maxX: 1, minZ: 0, maxZ: 1 };
  return footprints.reduce<HouseBounds>(
    (acc, [x, z, w, d]) => ({
      minX: Math.min(acc.minX, x),
      maxX: Math.max(acc.maxX, x + w),
      minZ: Math.min(acc.minZ, z),
      maxZ: Math.max(acc.maxZ, z + d),
    }),
    { minX: Infinity, maxX: -Infinity, minZ: Infinity, maxZ: -Infinity },
  );
}

function orbitPose(target: [number, number, number], distance: number): CameraPose {
  const [tx, ty, tz] = target;
  const horizontal = distance * Math.cos(ELEVATION);
  return {
    target,
    position: [tx + horizontal * Math.sin(AZIMUTH), ty + distance * Math.sin(ELEVATION), tz + horizontal * Math.cos(AZIMUTH)],
  };
}

export const FOV_DEGREES = 40;
/** Below 1 brings the default view closer; the orbit limits in HouseScene keep the view in range. */
const FIT_TIGHTNESS = 0.7;
/** Portrait (phone) fit: the whole plan must stay in view, so the default is wider. */
const PORTRAIT_FIT = 1.25;

/**
 * Distance at which a square of the given size fits the view. On a narrow (portrait) canvas the
 * horizontal field is the limit, so the distance grows as the aspect ratio falls below 1.
 */
export function distanceFor(size: number, aspect: number): number {
  const halfSize = size * 0.6;
  const tanHalf = Math.tan((FOV_DEGREES * Math.PI) / 360);
  return halfSize / (tanHalf * Math.min(1, aspect)) + 2;
}

export function poseFor(view: CameraView, bounds: HouseBounds, aspect: number): CameraPose {
  if (view.kind === "room") {
    const [x, z, w, d] = view.footprint;
    const target: [number, number, number] = [x + w / 2, FOCUS_HEIGHT, z + d / 2];
    return orbitPose(target, distanceFor(Math.max(w, d), aspect) * 0.7);
  }
  const target: [number, number, number] = [
    (bounds.minX + bounds.maxX) / 2,
    FOCUS_HEIGHT,
    (bounds.minZ + bounds.maxZ) / 2,
  ];
  const size = Math.max(bounds.maxX - bounds.minX, bounds.maxZ - bounds.minZ);
  if (view.kind === "top") {
    // Straight down, with a tiny z offset so the camera up-vector stays defined.
    return { target, position: [target[0], target[1] + distanceFor(size, aspect) * 1.1, target[2] + 0.01] };
  }
  // The apartment is longer than it is wide, so on a portrait canvas it is the width that clips.
  // Portrait views step back instead of tightening; landscape keeps the tighter default.
  const tightness = aspect < 1 ? PORTRAIT_FIT : FIT_TIGHTNESS;
  return orbitPose(target, distanceFor(size, aspect) * tightness);
}
