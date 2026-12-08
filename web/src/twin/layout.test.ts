import { describe, expect, it } from "vitest";
import { runTouchesFootprint, snapToWall, wallRuns, type WallRun } from "./layout";
import type { Footprint } from "./cameraViews";

const HOUSE: Footprint[] = [
  [0, 0, 6, 5],
  [6, 0, 4, 5],
];

describe("wallRuns", () => {
  it("merges the wall shared by two rooms and marks it shared", () => {
    const runs = wallRuns(HOUSE);
    const shared = runs.filter((r: WallRun) => r.shared);
    expect(shared).toHaveLength(1);
    expect(shared[0]).toMatchObject({ along: "z", coord: 6, start: 0, end: 5 });
  });

  it("marks only the perimeter walls as outer", () => {
    const outer = wallRuns(HOUSE).filter((r) => r.outer);
    expect(outer.every((r) => r.shared === false)).toBe(true);
    // Four exterior sides of a 10 x 5 house, each drawn once: top, bottom, left, right runs.
    expect(outer).toHaveLength(6);
  });

  it("keeps full height only on the back walls (low x or low z), so the near facade is cut", () => {
    const tall = wallRuns(HOUSE).filter((r) => r.tall);
    // Back wall of the living room, back wall of the bedroom, and the left wall of the living room.
    expect(tall).toHaveLength(3);
    expect(tall.every((r) => r.outer && r.coord === 0)).toBe(true);
    expect(wallRuns(HOUSE).filter((r) => r.outer && !r.tall).every((r) => r.coord > 0)).toBe(true);
  });
});

describe("snapToWall", () => {
  it("mounts an interior appliance on the wall nearest to it", () => {
    // Air conditioner in the living room, next to the shared wall at x = 6.
    const mount = snapToWall([5.9, 2.4, 1.0], HOUSE[0]!);
    expect(mount.along).toBe("z");
    expect(mount.coord).toBe(6);
    expect(mount.at).toBe(1.0);
    expect(mount.inward).toBe(-1);
  });

  it("mounts a TV on the far wall of the room it stands in", () => {
    const mount = snapToWall([3, 1.2, 4.9], HOUSE[0]!);
    expect(mount.along).toBe("x");
    expect(mount.coord).toBe(5);
  });
});

describe("runTouchesFootprint", () => {
  const living: Footprint = [0, 0, 6, 5];
  const runAt = (along: "x" | "z", coord: number, start: number, end: number): WallRun => ({
    key: `${along}:${coord}:${start}:${end}`,
    along,
    coord,
    start,
    end,
    shared: false,
    outer: false,
    tall: false,
  });

  it("accepts walls on the living room edges, including a shared partition", () => {
    expect(runTouchesFootprint(runAt("x", 0, 0, 6), living)).toBe(true);
    expect(runTouchesFootprint(runAt("z", 6, 0, 5), living)).toBe(true);
  });

  it("rejects a wall that only touches the room at a corner point", () => {
    expect(runTouchesFootprint(runAt("x", 0, 6, 10), living)).toBe(false);
  });

  it("rejects walls that do not lie on the room edge", () => {
    expect(runTouchesFootprint(runAt("x", 2, 0, 6), living)).toBe(false);
  });
});

