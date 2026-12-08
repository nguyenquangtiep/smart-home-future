// Geometry helpers that derive walls, doors and appliance mounts from backend footprints and
// device placements. Pure functions, so the rules are tested without WebGL.

import type { Footprint } from "./cameraViews";

export const WALL_HEIGHT = 2.7;
/** Height of a cut wall in the dollhouse cutaway (see Apartment.tsx). */
export const CUT_WALL_HEIGHT = 1.35;
export const WALL_THICKNESS = 0.14;
export const DOOR_WIDTH = 0.9;

/** A wall run: `along` is "x" for walls parallel to the x axis, "z" for walls parallel to z. */
export interface WallRun {
  key: string;
  along: "x" | "z";
  coord: number;
  start: number;
  end: number;
  /** Times this exact run appears among the room edges: 2 means a wall shared by two rooms. */
  shared: boolean;
  /** On the outside of the house. */
  outer: boolean;
  /**
   * A back wall of the house: full height, with its windows. Every other wall is cut low so the
   * dollhouse view shows the furniture (the near facade and the walls between rooms).
   */
  tall: boolean;
}

function round(value: number): number {
  return Math.round(value * 1000) / 1000;
}

function runKey(along: "x" | "z", coord: number, start: number, end: number): string {
  return `${along}:${round(coord)}:${round(start)}:${round(end)}`;
}

/** Walls are the room edges, with coincident edges merged into one run (a shared wall). */
export function wallRuns(footprints: readonly Footprint[]): WallRun[] {
  const counts = new Map<string, { run: Omit<WallRun, "shared" | "outer" | "tall">; count: number }>();
  const add = (along: "x" | "z", coord: number, start: number, end: number) => {
    const key = runKey(along, coord, start, end);
    const entry = counts.get(key);
    if (entry) entry.count += 1;
    else counts.set(key, { run: { key, along, coord, start, end }, count: 1 });
  };
  for (const [x, z, w, d] of footprints) {
    add("x", z, x, x + w);
    add("x", z + d, x, x + w);
    add("z", x, z, z + d);
    add("z", x + w, z, z + d);
  }
  const minX = Math.min(...footprints.map((f) => f[0]));
  const maxX = Math.max(...footprints.map((f) => f[0] + f[2]));
  const minZ = Math.min(...footprints.map((f) => f[1]));
  const maxZ = Math.max(...footprints.map((f) => f[1] + f[3]));
  return [...counts.values()].map(({ run, count }) => {
    const outer =
      (run.along === "x" && (run.coord === minZ || run.coord === maxZ)) ||
      (run.along === "z" && (run.coord === minX || run.coord === maxX));
    // The camera looks from +x and +z, so the walls at the low x and low z sides are the back walls.
    const tall = outer && ((run.along === "x" && run.coord === minZ) || (run.along === "z" && run.coord === minX));
    return { ...run, shared: count > 1, outer, tall };
  });
}

/** True when a wall run lies on an edge of the footprint with a stretch of positive length in common. */
export function runTouchesFootprint(run: WallRun, footprint: Footprint): boolean {
  const [x, z, w, d] = footprint;
  const overlap = (from: number, to: number, start: number, end: number) => Math.min(to, end) - Math.max(from, start) > 0;
  if (run.along === "x") {
    const onEdge = run.coord === z || run.coord === z + d;
    return onEdge && overlap(x, x + w, run.start, run.end);
  }
  const onEdge = run.coord === x || run.coord === x + w;
  return onEdge && overlap(z, z + d, run.start, run.end);
}

export interface WallMount {
  along: "x" | "z";
  /** The wall line the mount sits on. */
  coord: number;
  /** Position along that wall. */
  at: number;
  /** Key of the wall run it belongs to. */
  wallKey: string;
  /** +1 or -1: which side of the wall faces into the room. */
  inward: 1 | -1;
}

/** Snap a device position to the nearest wall of the room it stands in. */
export function snapToWall(position: readonly [number, number, number], footprint: Footprint): WallMount {
  const [px, , pz] = position;
  const [x, z, w, d] = footprint;
  const candidates: { distance: number; mount: WallMount }[] = [
    { distance: Math.abs(px - x), mount: { along: "z", coord: x, at: pz, wallKey: "", inward: 1 } },
    { distance: Math.abs(px - (x + w)), mount: { along: "z", coord: x + w, at: pz, wallKey: "", inward: -1 } },
    { distance: Math.abs(pz - z), mount: { along: "x", coord: z, at: px, wallKey: "", inward: 1 } },
    { distance: Math.abs(pz - (z + d)), mount: { along: "x", coord: z + d, at: px, wallKey: "", inward: -1 } },
  ];
  const nearest = candidates.reduce((best, c) => (c.distance < best.distance ? c : best));
  const m = nearest.mount;
  const wallKey = m.along === "x" ? runKey("x", m.coord, x, x + w) : runKey("z", m.coord, z, z + d);
  return { ...m, wallKey };
}
