import { describe, expect, it } from "vitest";
import snapshot from "./evidence.snapshot.json";
import { CONTROL_STATUS_ORDER, EVIDENCE, controlCounts, residualCounts, toEvidence } from "./evidence";

const rawSnapshot = (): typeof snapshot => structuredClone(snapshot);

describe("governance evidence snapshot", () => {
  it("holds the register and control counts the report describes", () => {
    // V5.0.2 added R-15..R-17 and C-18..C-20; V5.0.3 added R-18, R-19 and C-21..C-24.
    // Phase 6E added R-20 and R-21 and no C- controls.
    expect(EVIDENCE.risks).toHaveLength(21);
    expect(EVIDENCE.controls).toHaveLength(24);
  });

  it("counts controls per status in display order and totals to all controls", () => {
    const counts = controlCounts(EVIDENCE.controls);
    expect(counts.map((row) => row.status)).toEqual(CONTROL_STATUS_ORDER);
    expect(counts.reduce((sum, row) => sum + row.count, 0)).toBe(EVIDENCE.controls.length);
    expect(counts.find((row) => row.status === "verified")?.count).toBe(16);
    expect(counts.find((row) => row.status === "planned")?.count).toBe(2);
  });

  it("counts risks per residual level and totals to all risks", () => {
    const counts = residualCounts(EVIDENCE.risks);
    expect(counts.reduce((sum, row) => sum + row.count, 0)).toBe(EVIDENCE.risks.length);
  });

  it("reports measured results, and keeps them separate from proposed targets", () => {
    const { measured, proposed_targets: targets } = EVIDENCE.evaluation;
    expect(measured.total).toBeGreaterThan(0);
    expect(measured.passed).toBe(measured.total);
    expect(targets.pass_rate).toBeGreaterThan(0);
    expect(EVIDENCE.evaluation.suite).toBe("planning_control_vi");
  });

  it("refuses a control status it does not know", () => {
    const [first] = rawSnapshot().controls;
    if (first === undefined) throw new Error("snapshot has no controls");
    const broken = { ...first, status: "accepted" };
    expect(() => toEvidence({ ...rawSnapshot(), controls: [broken] })).toThrow(/unknown control status/);
  });
});
