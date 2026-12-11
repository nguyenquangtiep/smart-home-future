import { describe, expect, it } from "vitest";
import { glazingFrame, type GlazingSpec } from "./livingWindow";

const wall: GlazingSpec = { from: 3.25, to: 7.75, line: 0.07, bottom: 0, top: 2.8, along: "x", mullionSpacing: 1.4, barWidth: 0.05 };

describe("glazing frame", () => {
  const bars = glazingFrame(wall);

  it("builds head, sill, two jambs and evenly spaced mullions", () => {
    // 4.5 m of glass at a 1.4 m maximum spacing gives 4 bays, so 3 interior mullions (1.125 m apart).
    expect(bars.length).toBe(4 + 3);
  });

  it("keeps every bar inside the glass height and at the wall line", () => {
    for (const bar of bars) {
      expect(bar.centre[2]).toBeCloseTo(wall.line, 9);
      expect(bar.centre[1] - bar.size[1] / 2).toBeGreaterThanOrEqual(wall.bottom - 1e-9);
      expect(bar.centre[1] + bar.size[1] / 2).toBeLessThanOrEqual(wall.top + 1e-9);
    }
  });

  it("spans the full glass width with the head rail", () => {
    const head = bars.find((bar) => bar.size[0] > 4);
    expect(head).toBeDefined();
    expect(head!.centre[0]).toBeCloseTo((wall.from + wall.to) / 2, 9);
    expect(head!.size[0]).toBeCloseTo(wall.to - wall.from, 9);
  });

  it("swaps axes for a wall that runs along z", () => {
    const along = glazingFrame({ ...wall, along: "z", line: 3.0, from: 0, to: 4.5 });
    for (const bar of along) expect(bar.centre[0]).toBeCloseTo(3.0, 9);
  });
});
