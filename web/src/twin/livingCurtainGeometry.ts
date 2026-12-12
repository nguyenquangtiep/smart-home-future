// Shapes one curtain panel in place. A panel's mesh is created once; each animation frame rewrites its vertices for the
// width and fold count of the drawn closure, so no geometry is allocated or re-uploaded per frame.
//
// The vertex layout matches a PlaneGeometry of the same size: columns run across the panel, and the fold profile is
// the same function the static panel uses, so a shaped panel and a freshly built one are identical.

import type { BufferGeometry } from "three";
import { curtainFoldProfile } from "./livingMaterials";

/** Vertex columns across one panel. Enough for smooth pleats; the static and the animated panel use the same count. */
export const CURTAIN_COLUMNS = 48;

/**
 * Writes a panel's width and pleats into a plane created with CURTAIN_COLUMNS columns. The plane's height is left as
 * it was built. Only the X and Z coordinates change, so the rail, the panel's height and its position stay put.
 */
export function shapeCurtainGeometry(geometry: BufferGeometry, width: number, folds: number, amplitude: number): void {
  const positions = geometry.getAttribute("position");
  const profile = curtainFoldProfile(folds, amplitude, CURTAIN_COLUMNS + 1);
  for (let i = 0; i < positions.count; i += 1) {
    const column = i % (CURTAIN_COLUMNS + 1);
    positions.setX(i, (column / CURTAIN_COLUMNS - 0.5) * width);
    positions.setZ(i, profile[column] ?? 0);
  }
  positions.needsUpdate = true;
  geometry.computeVertexNormals();
}
