// Window curtains as one structure, shared by the living room and the bedrooms. A pair of panels hangs from a
// ceiling rail beside a window. `closure` says how far the panels are drawn across the glass: 0 stacks each panel
// at its jamb (the open state), 1 meets the two panels at the window centre (the closed state). A value between
// them is the partial-open geometry that a future curtain device will drive. No device is connected here: the
// default is the open state, which is what the architectural preview shows.

import { NEUTRAL } from "./livingPalette";
import { WALL_HEIGHT } from "./livingGeometry";
import { boxAt, type Primitive } from "./livingPrimitives";

/** Height of the curtain panels: just below the ceiling, where the rail sits. */
export const CURTAIN_HEIGHT = WALL_HEIGHT - 0.06;
/** Curtain fabric overlaps the glass edge by this much, so a closed pair covers the whole window. */
const EDGE_OVERLAP = 0.1;
/** Pleat depth in metres: the fabric bends this far toward and away from the wall. */
const PLEAT_AMPLITUDE = 0.07;
/** Folds per metre of panel width. Gives four pleats on an open 0.5 m panel. */
const FOLDS_PER_METRE = 8;
/** The rail runs this far past the glass on each side. */
const RAIL_OVERHANG = 0.15;

export interface CurtainSpec {
  roomId: string;
  /** Prefix of the primitive ids: "<prefix>-west", "<prefix>-east" and "<prefix>-track". */
  idPrefix: string;
  /** Coordinate of the wall centre line on the axis that runs across the wall (z for a north or south wall). */
  wallLine: number;
  /** Signed distance from the wall centre line to the curtain plane, positive toward +z. */
  inward: number;
  /** Window edges along the wall, in metres. */
  windowFrom: number;
  windowTo: number;
  /** Width of one panel when open. */
  stackWidth?: number;
  /** Outer edge of the west and east panels when open. Defaults to the window edges plus the overlap. */
  openWestEdge?: number;
  openEastEdge?: number;
  /** Panel height and rail height, in metres. */
  height: number;
  /** 0 = open (panels stacked at the jambs), 1 = closed (panels meet at the centre). Clamped to [0, 1]. */
  closure?: number;
}

const DEFAULT_STACK_WIDTH = 0.5;

function lerp(from: number, to: number, t: number): number {
  return from + (to - from) * t;
}

/**
 * Curtain panels and their rail for one window. The panel edges move linearly from the open position to the
 * closed position, so the pleats and the rail length follow the closure smoothly.
 */
export function curtainSet(spec: CurtainSpec): Primitive[] {
  const closure = Math.min(1, Math.max(0, spec.closure ?? 0));
  const stack = spec.stackWidth ?? DEFAULT_STACK_WIDTH;
  const westOpen = spec.openWestEdge ?? spec.windowFrom - EDGE_OVERLAP;
  const eastOpen = spec.openEastEdge ?? spec.windowTo + EDGE_OVERLAP;
  const middle = (spec.windowFrom + spec.windowTo) / 2;
  const planeZ = spec.wallLine + spec.inward;

  const west = {
    left: lerp(westOpen, spec.windowFrom - EDGE_OVERLAP, closure),
    right: lerp(westOpen + stack, middle + EDGE_OVERLAP / 2, closure),
  };
  const east = {
    left: lerp(eastOpen - stack, middle - EDGE_OVERLAP / 2, closure),
    right: lerp(eastOpen, spec.windowTo + EDGE_OVERLAP, closure),
  };

  const panel = (id: string, edges: { left: number; right: number }): Primitive => {
    const width = edges.right - edges.left;
    return {
      id,
      roomId: spec.roomId,
      shape: "curtain",
      at: [(edges.left + edges.right) / 2, spec.height / 2, planeZ],
      width,
      height: spec.height,
      folds: Math.max(2, Math.round(width * FOLDS_PER_METRE)),
      amplitude: PLEAT_AMPLITUDE,
      color: NEUTRAL.upholsteryGrey,
      material: "fabric",
    };
  };

  const railLength = spec.windowTo - spec.windowFrom + 2 * RAIL_OVERHANG;
  return [
    panel(`${spec.idPrefix}-west`, west),
    panel(`${spec.idPrefix}-east`, east),
    boxAt(spec.roomId, `${spec.idPrefix}-track`, [middle, spec.height, planeZ - 0.02], [railLength, 0.03, 0.04], NEUTRAL.graphite, "metal"),
  ];
}
