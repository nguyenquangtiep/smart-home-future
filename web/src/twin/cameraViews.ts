// Camera poses derived from the backend room footprints and device placements. Nothing here is
// hard-coded to the demo layout: a different home with other footprints fits the same way.

export type Footprint = readonly [number, number, number, number];
export type Vec3 = readonly [number, number, number];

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

export const FOV_DEGREES = 40;

const AZIMUTH = 0.75; // radians around the vertical axis, a three-quarter view
const ELEVATION = 0.8; // radians above the floor, about 46 degrees
const FOCUS_HEIGHT = 1.0; // metres: aim at furniture height, not the floor
/** Height of the tallest wall, in metres. Kept equal to WALL_HEIGHT in layout.ts (tested). */
export const SCENE_TOP = 2.7;
/** Share of the viewport kept empty at each edge, so hotspots at the rim are not clipped. */
const EDGE_MARGIN = 0.1;
const NEAR_PLANE = 0.1;
/**
 * The floor slab in Apartment.tsx reaches about 0.6 m beyond the room footprints. The fit includes
 * it, so the slab corners are not clipped at the bottom of the viewport.
 */
export const FLOOR_SLAB_MARGIN = 0.6;
const UP: Vec3 = [0, 1, 0];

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

/** The eight corners of a box from the floor to the wall top. */
export function boxCorners(bounds: HouseBounds): Vec3[] {
  const corners: Vec3[] = [];
  for (const x of [bounds.minX, bounds.maxX]) {
    for (const y of [0, SCENE_TOP]) {
      for (const z of [bounds.minZ, bounds.maxZ]) corners.push([x, y, z]);
    }
  }
  return corners;
}

type V = Vec3;
const sub = (a: V, b: V): V => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a: V, b: V): V => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const scale = (a: V, s: number): V => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a: V, b: V): number => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a: V, b: V): V => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const normalize = (a: V): V => scale(a, 1 / Math.hypot(a[0], a[1], a[2]));

/**
 * Wide viewports (desktop) are height-bound at the default angle: the house fills about 80% of the
 * height but only about half of the width. A flatter orbit on those viewports widens the silhouette.
 * Narrow viewports (phones) keep the default angle. The threshold is the aspect ratio of the canvas.
 */
export const WIDE_ASPECT = 1.5;
const WIDE_ELEVATION = 0.6; // about 34 degrees
const WIDE_AZIMUTH = 0.55; // about 32 degrees

/** Unit vector from the target toward the camera for the three-quarter orbit at a given canvas aspect. */
export function orbitDirection(aspect: number): V {
  const elevation = aspect >= WIDE_ASPECT ? WIDE_ELEVATION : ELEVATION;
  const azimuth = aspect >= WIDE_ASPECT ? WIDE_AZIMUTH : AZIMUTH;
  return [Math.cos(elevation) * Math.sin(azimuth), Math.sin(elevation), Math.cos(elevation) * Math.cos(azimuth)];
}
/** Straight down, with a tiny z offset so the camera up-vector stays defined. */
const TOP_DIRECTION: V = normalize([0, 1, 0.01]);

/**
 * The smallest camera distance at which every point lands inside the viewport (with the edge
 * margin), for a camera at `target + distance * direction` looking at `target`. Points are
 * projected with the same perspective model three.js uses for the vertical field of view.
 */
export function fitDistance(points: readonly Vec3[], target: Vec3, direction: Vec3, aspect: number): number {
  const tanHalfFov = Math.tan((FOV_DEGREES * Math.PI) / 360);
  const forward = scale(direction, -1);
  const right = normalize(cross(forward, UP));
  const up = cross(right, forward);
  const fill = 1 - EDGE_MARGIN;
  const fits = (distance: number): boolean => {
    const eye = add(target, scale(direction, distance));
    return points.every((point) => {
      const offset = sub(point, eye);
      const depth = dot(offset, forward);
      if (depth <= NEAR_PLANE) return false;
      const halfHeight = depth * tanHalfFov * fill;
      const halfWidth = halfHeight * aspect;
      return Math.abs(dot(offset, right)) <= halfWidth && Math.abs(dot(offset, up)) <= halfHeight;
    });
  };
  let near = NEAR_PLANE * 2;
  let far = 200;
  if (!fits(far)) return far;
  // Bisection: the fit test is monotonic in distance for points in front of the camera.
  for (let step = 0; step < 60; step += 1) {
    const middle = (near + far) / 2;
    if (fits(middle)) far = middle;
    else near = middle;
  }
  return far;
}

function poseAt(target: V, direction: V, distance: number): CameraPose {
  const position = add(target, scale(direction, distance));
  return { target: [...target], position: [...position] };
}

function insideFootprint(point: Vec3, footprint: Footprint): boolean {
  const [x, z, w, d] = footprint;
  return point[0] >= x && point[0] <= x + w && point[2] >= z && point[2] <= z + d;
}

/**
 * Camera pose for a view. `anchors` are the 3D points that must stay visible (device hotspots);
 * the fit uses the whole house and every anchor, a room focus only the anchors inside that room.
 */
export function poseFor(view: CameraView, bounds: HouseBounds, aspect: number, anchors: readonly Vec3[] = []): CameraPose {
  if (view.kind === "room") {
    const [x, z, w, d] = view.footprint;
    const target: V = [x + w / 2, FOCUS_HEIGHT, z + d / 2];
    const corners: Vec3[] = [
      [x, 0, z], [x + w, 0, z], [x, 0, z + d], [x + w, 0, z + d],
      [x, SCENE_TOP, z], [x + w, SCENE_TOP, z], [x, SCENE_TOP, z + d], [x + w, SCENE_TOP, z + d],
    ];
    const inRoom = anchors.filter((point) => insideFootprint(point, view.footprint));
    const direction = orbitDirection(aspect);
    return poseAt(target, direction, fitDistance([...corners, ...inRoom], target, direction, aspect));
  }
  const target: V = [(bounds.minX + bounds.maxX) / 2, FOCUS_HEIGHT, (bounds.minZ + bounds.maxZ) / 2];
  const direction = view.kind === "top" ? TOP_DIRECTION : orbitDirection(aspect);
  const slab: HouseBounds = {
    minX: bounds.minX - FLOOR_SLAB_MARGIN,
    maxX: bounds.maxX + FLOOR_SLAB_MARGIN,
    minZ: bounds.minZ - FLOOR_SLAB_MARGIN,
    maxZ: bounds.maxZ + FLOOR_SLAB_MARGIN,
  };
  const points = [...boxCorners(slab), ...anchors];
  return poseAt(target, direction, fitDistance(points, target, direction, aspect));
}

/** Projects a point to normalised device coordinates (-1..1 on both axes) for a fitted pose. */
export function projectNdc(point: Vec3, pose: CameraPose, aspect: number): [number, number] | null {
  const forward = normalize(sub(pose.target, pose.position));
  const right = normalize(cross(forward, UP));
  const up = cross(right, forward);
  const offset = sub(point, pose.position);
  const depth = dot(offset, forward);
  if (depth <= NEAR_PLANE) return null;
  const tanHalfFov = Math.tan((FOV_DEGREES * Math.PI) / 360);
  return [dot(offset, right) / (depth * tanHalfFov * aspect), dot(offset, up) / (depth * tanHalfFov)];
}
