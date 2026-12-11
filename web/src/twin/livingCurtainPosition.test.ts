import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { FURNITURE_ATTACHMENTS } from "./livingAttachments";
import { closureForPosition, CURTAIN_HEIGHT, curtainPanel, curtainSet, liftedCurtainPanel, type CurtainPanelSource, type CurtainSpec } from "./livingCurtains";
import { floorElevation, floorPrimitives } from "./livingFurnishing";
import type { CurtainPrimitive, Primitive } from "./livingPrimitives";

const SPEC: CurtainSpec = {
  roomId: "lh-living",
  idPrefix: "curtain",
  wallLine: 0.07,
  inward: 0.17,
  windowFrom: 3.25,
  windowTo: 7.75,
  height: CURTAIN_HEIGHT,
};

/** The five supported confirmed positions, as closures. */
const POSITIONS = [0, 25, 50, 75, 100] as const;

function westAt(closure: number): CurtainPrimitive {
  return curtainPanel({ spec: SPEC, side: "west" }, closure);
}

function eastAt(closure: number): CurtainPrimitive {
  return curtainPanel({ spec: SPEC, side: "east" }, closure);
}

describe("closureForPosition", () => {
  it("maps the backend position to the panel closure: 0 % is closed (1), 100 % is open (0)", () => {
    expect(closureForPosition(0)).toBe(1);
    expect(closureForPosition(25)).toBeCloseTo(0.75, 9);
    expect(closureForPosition(50)).toBeCloseTo(0.5, 9);
    expect(closureForPosition(75)).toBeCloseTo(0.25, 9);
    expect(closureForPosition(100)).toBe(0);
  });

  it("refuses anything that is not a percentage, so a bad value is never drawn as a position", () => {
    for (const value of [-1, 100.5, 101, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(closureForPosition(value)).toBeNull();
    }
  });
});

describe("curtainPanel at each supported position", () => {
  it("is identical to the static open panel at closure 0, so the default view does not move", () => {
    const fromSet = curtainSet(SPEC).find((p): p is CurtainPrimitive => p.id === "curtain-west" && p.shape === "curtain");
    expect(fromSet).toBeDefined();
    expect(westAt(0).at).toEqual(fromSet?.at);
    expect(westAt(0).width).toBeCloseTo(fromSet?.width ?? Number.NaN, 9);
  });

  it("changes the drawn geometry at every supported position, so no two positions look the same", () => {
    const widths = POSITIONS.map((p) => westAt(closureForPosition(p) ?? 0).width);
    const centres = POSITIONS.map((p) => westAt(closureForPosition(p) ?? 0).at[0]);
    expect(new Set(widths.map((w) => w.toFixed(6))).size).toBe(POSITIONS.length);
    expect(new Set(centres.map((c) => c.toFixed(6))).size).toBe(POSITIONS.length);
  });

  it("widens the panel as the position closes, from the open jamb to the window centre", () => {
    const widths = POSITIONS.map((p) => westAt(closureForPosition(p) ?? 0).width);
    // POSITIONS run from closed (0 %) to open (100 %), so the width falls monotonically.
    for (let i = 1; i < widths.length; i += 1) {
      expect(widths[i]!).toBeLessThan(widths[i - 1]!);
    }
  });

  it("meets the two panels when closed, so the closed pair covers the whole window", () => {
    const west = westAt(1);
    const east = eastAt(1);
    const westRight = west.at[0] + west.width / 2;
    const eastLeft = east.at[0] - east.width / 2;
    expect(westRight).toBeGreaterThanOrEqual(eastLeft);
    expect(west.at[0] - west.width / 2).toBeLessThanOrEqual(SPEC.windowFrom);
    expect(east.at[0] + east.width / 2).toBeGreaterThanOrEqual(SPEC.windowTo);
  });

  it("clamps a closure outside [0, 1] to the nearest supported state", () => {
    expect(westAt(-1).at).toEqual(westAt(0).at);
    expect(westAt(2).at).toEqual(westAt(1).at);
  });

  it("keeps the window source on the panel, so a later confirmed position can redraw it", () => {
    const source: CurtainPanelSource = { spec: SPEC, side: "west" };
    expect(curtainPanel(source, 0.5).curtain).toEqual(source);
  });
});

describe("redrawn curtains stay on their own floor", () => {
  const upperId = LIVING_HOME.floors.find((floor) => floor.level === 1)?.id ?? "";
  const groundId = LIVING_HOME.floors.find((floor) => floor.level === 0)?.id ?? "";
  const lifted = (floorId: string) =>
    floorPrimitives(LIVING_HOME, [floorId]).filter((p: Primitive): p is CurtainPrimitive => p.shape === "curtain");

  it("keeps every upper-floor curtain at the upper-floor height at every position", () => {
    const upper = lifted(upperId);
    expect(upper.length).toBeGreaterThan(0);
    const elevation = floorElevation(LIVING_HOME, upperId);
    for (const panel of upper) {
      for (const p of POSITIONS) {
        const redrawn = liftedCurtainPanel(panel, closureForPosition(p) ?? 0);
        expect(redrawn.at[1], `${panel.id} at ${p}%`).toBeCloseTo(elevation + CURTAIN_HEIGHT / 2, 6);
      }
    }
  });

  it("keeps ground-floor curtains at ground height, where no elevation applies", () => {
    const ground = lifted(groundId);
    expect(ground.length).toBeGreaterThan(0);
    for (const panel of ground) {
      expect(liftedCurtainPanel(panel, 0.5).at[1], panel.id).toBeCloseTo(CURTAIN_HEIGHT / 2, 6);
    }
  });

  it("moves only vertically when lifting, so the plan position is the same as the floor-local panel", () => {
    for (const panel of lifted(upperId)) {
      const local = curtainPanel(panel.curtain, 0.5);
      const redrawn = liftedCurtainPanel(panel, 0.5);
      expect(redrawn.at[0]).toBeCloseTo(local.at[0], 9);
      expect(redrawn.at[2]).toBeCloseTo(local.at[2], 9);
    }
  });
});

describe("curtain attachments name real panels", () => {
  const floors = LIVING_HOME.floors.map((floor) => floor.id);
  const panels = floorPrimitives(LIVING_HOME, floors).filter((p: Primitive): p is CurtainPrimitive => p.shape === "curtain");
  const curtainAttachments = FURNITURE_ATTACHMENTS.filter((point) => point.kind === "curtain");

  it("gives every curtain attachment a drawn panel with the same room", () => {
    expect(curtainAttachments.length).toBe(8);
    for (const point of curtainAttachments) {
      const panel = panels.find((p) => p.id === point.visualRef);
      expect(panel, point.id).toBeDefined();
      expect(panel?.roomId, point.id).toBe(point.roomId);
    }
  });

  it("gives every panel an id that matches its window spec and side", () => {
    for (const panel of panels) {
      expect(panel.id).toBe(`${panel.curtain.spec.idPrefix}-${panel.curtain.side}`);
    }
  });
});
