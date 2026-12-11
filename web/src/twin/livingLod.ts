// Level of detail for furniture geometry. The canonical house keeps every primitive; only the tessellation of the
// curved shapes changes. The inspected room is always drawn in detail. Other furniture follows the quality preset:
// the overview geometry is coarser, and the difference is small at the camera distances of the whole-house and
// floor views. Segment counts are the only thing that changes, so the silhouette and the placement stay the same.

import type { QualityProfile } from "./livingQuality";

export interface LodSegments {
  /** Latitude and longitude segments of a soft upholstery block. */
  soft: readonly [number, number];
  /** Radial segments of a cylinder. */
  cylinder: number;
  /** Width and height segments of a sphere. */
  sphere: readonly [number, number];
}

export type DetailLevel = "detail" | "overview";

export const DETAIL_SEGMENTS: LodSegments = { soft: [24, 40], cylinder: 28, sphere: [24, 16] };
export const OVERVIEW_SEGMENTS: LodSegments = { soft: [10, 16], cylinder: 12, sphere: [8, 6] };

export function segmentsFor(level: DetailLevel): LodSegments {
  return level === "detail" ? DETAIL_SEGMENTS : OVERVIEW_SEGMENTS;
}

/**
 * The detail level of one room's furniture. The inspected room is detailed. Other rooms use the preset's distant
 * level. With no inspected room, every room uses the preset's distant level.
 */
export function detailFor(roomId: string, inspectedRoomId: string | null, quality: Pick<QualityProfile, "distantDetail">): DetailLevel {
  if (roomId === inspectedRoomId) return "detail";
  return quality.distantDetail;
}
