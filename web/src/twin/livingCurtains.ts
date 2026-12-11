// Window curtains as one structure, shared by the living room and the bedrooms. A pair of panels hangs from a
// ceiling rail beside a window. `closure` says how far the panels are drawn across the glass: 0 stacks each panel
// at its jamb (the open state), 1 meets the two panels at the window centre (the closed state). A value between
// them is the partial-open geometry that a verified device position drives: the backend reports position 0 for
// closed and 100 for open, and `closureForPosition` converts it. Without a confirmed position the panels keep the
// architectural default, which is the open state.
//
// Each panel keeps its window spec, so the scene can redraw one panel at a new closure without rebuilding the
// furniture. The static set and the live redraw use the same geometry function, so they cannot drift apart.

import { NEUTRAL } from "./livingPalette";
import { WALL_HEIGHT } from "./livingGeometry";
import { boxAt, type CurtainPrimitive, type Primitive } from "./livingPrimitives";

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

/** Which of the two panels of a window this is. */
export type CurtainSide = "west" | "east";

/** The window a panel belongs to, and its side. Kept on the primitive so the panel can be redrawn. */
export interface CurtainPanelSource {
  spec: CurtainSpec;
  side: CurtainSide;
}

function lerp(from: number, to: number, t: number): number {
  return from + (to - from) * t;
}

/**
 * Converts a backend curtain position to a panel closure. The backend reports 0 for closed and 100 for open, and the
 * panel geometry uses 1 for closed and 0 for open. Returns null for anything that is not a percentage, so a bad
 * value is never drawn as a position.
 */
export function closureForPosition(position: number): number | null {
  if (!Number.isFinite(position) || position < 0 || position > 100) return null;
  return (100 - position) / 100;
}

/** Edges of one panel along the wall, for a closure. Linear between the open and the closed edges. */
function panelEdges(spec: CurtainSpec, side: CurtainSide, closure: number): { left: number; right: number } {
  const stack = spec.stackWidth ?? DEFAULT_STACK_WIDTH;
  const westOpen = spec.openWestEdge ?? spec.windowFrom - EDGE_OVERLAP;
  const eastOpen = spec.openEastEdge ?? spec.windowTo + EDGE_OVERLAP;
  const middle = (spec.windowFrom + spec.windowTo) / 2;
  if (side === "west") {
    return {
      left: lerp(westOpen, spec.windowFrom - EDGE_OVERLAP, closure),
      right: lerp(westOpen + stack, middle + EDGE_OVERLAP / 2, closure),
    };
  }
  return {
    left: lerp(eastOpen - stack, middle - EDGE_OVERLAP / 2, closure),
    right: lerp(eastOpen, spec.windowTo + EDGE_OVERLAP, closure),
  };
}

/**
 * A redrawn panel placed on its floor. curtainPanel works in floor-local height, while a primitive from
 * floorPrimitives is already raised to its floor's elevation. The elevation is read from that primitive, so an
 * upper-floor curtain stays at upper-floor height after a redraw.
 */
export function liftedCurtainPanel(primitive: CurtainPrimitive, closure: number): CurtainPrimitive {
  const elevation = primitive.at[1] - curtainPanel(primitive.curtain, 0).at[1];
  const panel = curtainPanel(primitive.curtain, closure);
  return { ...panel, at: [panel.at[0], panel.at[1] + elevation, panel.at[2]] };
}

/** One curtain panel at a closure. The static set and the live redraw both come from here. */
export function curtainPanel(source: CurtainPanelSource, closure: number): CurtainPrimitive {
  const { spec, side } = source;
  const clamped = Math.min(1, Math.max(0, closure));
  const edges = panelEdges(spec, side, clamped);
  const width = edges.right - edges.left;
  return {
    id: `${spec.idPrefix}-${side}`,
    roomId: spec.roomId,
    shape: "curtain",
    at: [(edges.left + edges.right) / 2, spec.height / 2, spec.wallLine + spec.inward],
    width,
    height: spec.height,
    folds: Math.max(2, Math.round(width * FOLDS_PER_METRE)),
    amplitude: PLEAT_AMPLITUDE,
    color: NEUTRAL.upholsteryGrey,
    material: "fabric",
    curtain: source,
  };
}

/**
 * Curtain panels and their rail for one window, at the closure in the spec (open by default). The panel edges move
 * linearly from the open position to the closed position, so the pleats and the rail length follow the closure.
 */
export function curtainSet(spec: CurtainSpec): Primitive[] {
  const closure = spec.closure ?? 0;
  const middle = (spec.windowFrom + spec.windowTo) / 2;
  const planeZ = spec.wallLine + spec.inward;
  const railLength = spec.windowTo - spec.windowFrom + 2 * RAIL_OVERHANG;
  return [
    curtainPanel({ spec, side: "west" }, closure),
    curtainPanel({ spec, side: "east" }, closure),
    boxAt(spec.roomId, `${spec.idPrefix}-track`, [middle, spec.height, planeZ - 0.02], [railLength, 0.03, 0.04], NEUTRAL.graphite, "metal"),
  ];
}
