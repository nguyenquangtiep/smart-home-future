import { describe, expect, it } from "vitest";
import { CURTAIN_SETTLE_EPSILON, approachClosure, isClosureSettled, panelOpenness, windowOpenness } from "./livingCurtainMotion";

const FRAME = 1 / 60;

/** Runs frames until the closure settles, and returns the frame count. Bounded so a regression cannot hang the suite. */
function framesToSettle(start: number, target: number): number {
  let value = start;
  for (let frame = 1; frame <= 600; frame += 1) {
    value = approachClosure(value, target, FRAME, false);
    if (isClosureSettled(value, target)) return frame;
  }
  throw new Error(`closure did not settle from ${start} to ${target}`);
}

describe("approachClosure", () => {
  it("moves monotonically from the current value toward the target without overshoot", () => {
    let value = 1;
    let previous = value;
    for (let frame = 0; frame < 120; frame += 1) {
      value = approachClosure(value, 0, FRAME, false);
      expect(value).toBeLessThanOrEqual(previous);
      expect(value).toBeGreaterThanOrEqual(0);
      previous = value;
    }
    expect(value).toBe(0);
  });

  it("settles from fully closed to fully open within 1.5 seconds at the default rate", () => {
    expect(framesToSettle(1, 0)).toBeLessThanOrEqual(90);
    expect(framesToSettle(0, 0.5)).toBeLessThanOrEqual(90);
  });

  it("starts from the current visual position when the target changes mid-animation", () => {
    const midway = approachClosure(1, 0, FRAME * 10, false);
    expect(midway).toBeGreaterThan(0);
    expect(midway).toBeLessThan(1);
    const reversed = approachClosure(midway, 1, FRAME, false);
    expect(reversed).toBeGreaterThan(midway);
    expect(reversed).toBeLessThan(1);
  });

  it("spreads a move over several frames after a long idle gap instead of jumping to the target", () => {
    // Five seconds of idle time must not complete the move in one frame: that would hide the motion entirely.
    const afterIdle = approachClosure(1, 0, 5, false);
    expect(afterIdle).toBeGreaterThan(0.5);
    expect(afterIdle).toBeLessThan(1);
    expect(framesToSettle(1, 0)).toBeGreaterThan(10);
  });

  it("snaps at once with reduced motion, with no intermediate value", () => {
    expect(approachClosure(1, 0.25, FRAME, true)).toBe(0.25);
    expect(approachClosure(0, 1, 0, true)).toBe(1);
  });

  it("keeps the current value when the clock delta is invalid", () => {
    expect(approachClosure(0.4, 0, Number.NaN, false)).toBe(0.4);
    expect(approachClosure(0.4, 0, -1, false)).toBe(0.4);
    expect(approachClosure(0.4, 0, Number.POSITIVE_INFINITY, false)).toBe(0.4);
  });

  it("returns the target exactly once the gap is inside the settle threshold", () => {
    expect(approachClosure(0.5 + CURTAIN_SETTLE_EPSILON / 2, 0.5, FRAME, false)).toBe(0.5);
  });

  it("leaves a repeated identical target untouched, so no frames are requested", () => {
    expect(approachClosure(0.5, 0.5, FRAME, false)).toBe(0.5);
    expect(isClosureSettled(0.5, 0.5)).toBe(true);
  });
});

describe("isClosureSettled", () => {
  it("is false while the drawn closure is still moving", () => {
    expect(isClosureSettled(0.6, 0.2)).toBe(false);
  });

  it("is true inside the settle threshold", () => {
    expect(isClosureSettled(0.2 + CURTAIN_SETTLE_EPSILON / 2, 0.2)).toBe(true);
  });
});

describe("panelOpenness and windowOpenness", () => {
  it("maps closed to 0 and open to 1, linearly", () => {
    expect(panelOpenness(1)).toBe(0);
    expect(panelOpenness(0)).toBe(1);
    expect(panelOpenness(0.5)).toBeCloseTo(0.5);
  });

  it("clamps out-of-range closures so daylight cannot be negative or exceed the open window", () => {
    expect(panelOpenness(-0.5)).toBe(1);
    expect(panelOpenness(2)).toBe(0);
    expect(panelOpenness(Number.NaN)).toBe(1);
  });

  it("averages the openness of a window's panels", () => {
    expect(windowOpenness([1, 1])).toBe(0);
    expect(windowOpenness([0, 0])).toBe(1);
    expect(windowOpenness([1, 0])).toBeCloseTo(0.5);
  });

  it("treats a window with no panels as open, which keeps the approved look", () => {
    expect(windowOpenness([])).toBe(1);
  });
});
