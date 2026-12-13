// Temporary cutaway for room inspection. In a small room the eye-level camera stands less than a metre from the
// walls, so a wall can fill the frame and hide the furniture behind it. While a room is being inspected, wall pieces
// closer than CUTAWAY_RADIUS to the camera are not drawn. This is a view setting only: the walls stay in the house
// model, and the 2D plan and the other views are unchanged. Pure functions, tested without WebGL.

import type { WallPiece } from "./livingGeometry";

/**
 * Walls nearer than this to the inspection camera are hidden, in metres. Measured on the bathrooms: the wall that
 * fills the frame of the ground bathroom is 1.25 m from its eye-level camera, so 1.2 m left it visible.
 */
export const CUTAWAY_RADIUS = 1.5;

export interface PlanPoint {
  x: number;
  z: number;
}

/** Inspection view of one small room: its id, the camera and the look-at point, all in plan coordinates. */
export interface RoomCutawayView {
  roomId: string;
  camera: PlanPoint;
  target: PlanPoint;
}

/** A room whose shorter side is at most this is "small": its far walls fill the eye-level frame. */
export const SMALL_ROOM_SIDE = 3.5;
/** Half the horizontal angle, in degrees, that the walls of the inspected room may fall in and still be hidden. */
const VIEW_CONE_HALF_ANGLE = 35;
/** A wall this close to the look-at point is the wall the point sits on, so it is never hidden. */
export const TARGET_WALL_KEEP = 0.35;
/** Walls farther than this from the camera are not hidden by the view cone. Larger rooms keep their walls. */
const VIEW_CONE_MAX_DISTANCE = 3;

/**
 * True when a wall of the inspected small room lies in front of the camera, inside its horizontal view cone and
 * closer than VIEW_CONE_MAX_DISTANCE. Only walls of that room are hidden; neighbouring rooms and the outside stay.
 */
export function blocksRoomView(piece: Pick<WallPiece, "along" | "line" | "from" | "to"> & { roomId: string | null }, view: RoomCutawayView): boolean {
  if (piece.roomId !== view.roomId) return false;
  // The wall that carries the look-at point (a device mounted on it, such as a lock or an air conditioner) stays visible.
  if (distanceToWall(piece, view.target) <= TARGET_WALL_KEEP) return false;
  const heading = Math.atan2(view.target.x - view.camera.x, view.target.z - view.camera.z);
  const samples: PlanPoint[] = [piece.from, (piece.from + piece.to) / 2, piece.to].map((t) =>
    piece.along === "x" ? { x: t, z: piece.line } : { x: piece.line, z: t },
  );
  return samples.some((point) => {
    const bearing = Math.atan2(point.x - view.camera.x, point.z - view.camera.z);
    const offset = Math.abs(((bearing - heading) * 180) / Math.PI + 540) % 360 - 180;
    const distance = Math.hypot(point.x - view.camera.x, point.z - view.camera.z);
    return Math.abs(offset) <= VIEW_CONE_HALF_ANGLE && distance <= VIEW_CONE_MAX_DISTANCE;
  });
}

/** Shortest plan distance from a point to a wall piece, which is a straight segment. */
export function distanceToWall(piece: Pick<WallPiece, "along" | "line" | "from" | "to">, point: PlanPoint): number {
  const alongX = piece.along === "x";
  const ax = alongX ? piece.from : piece.line;
  const az = alongX ? piece.line : piece.from;
  const bx = alongX ? piece.to : piece.line;
  const bz = alongX ? piece.line : piece.to;
  const dx = bx - ax;
  const dz = bz - az;
  const lengthSquared = dx * dx + dz * dz;
  const t = lengthSquared === 0 ? 0 : Math.min(1, Math.max(0, ((point.x - ax) * dx + (point.z - az) * dz) / lengthSquared));
  return Math.hypot(point.x - (ax + t * dx), point.z - (az + t * dz));
}

/** True when the piece is hidden by the cutaway. Without a camera, nothing is hidden. */
export function hiddenByCutaway(piece: Pick<WallPiece, "along" | "line" | "from" | "to">, camera: PlanPoint | null, radius = CUTAWAY_RADIUS): boolean {
  return camera !== null && distanceToWall(piece, camera) < radius;
}
