import { describe, expect, it } from "vitest";
import { equatorLoop, softBlockMesh } from "./livingShapes";

const SEGMENTS: readonly [number, number] = [16, 24];

describe("soft block mesh", () => {
  it("creates one vertex per grid point and two triangles per grid cell", () => {
    const mesh = softBlockMesh({ halfSize: [0.5, 0.1, 0.6], exponent: 0.3, crown: 0, lean: 0, segments: SEGMENTS });
    expect(mesh.positions.length / 3).toBe((SEGMENTS[0] + 1) * (SEGMENTS[1] + 1));
    expect(mesh.indices.length / 3).toBe(SEGMENTS[0] * SEGMENTS[1] * 2);
  });

  it("stays inside its half extents when there is no crown or lean", () => {
    const [a, b, c] = [0.5, 0.1, 0.6];
    const mesh = softBlockMesh({ halfSize: [a, b, c], exponent: 0.3, crown: 0, lean: 0, segments: SEGMENTS });
    for (let i = 0; i < mesh.positions.length; i += 3) {
      expect(Math.abs(mesh.positions[i] ?? 9)).toBeLessThanOrEqual(a + 1e-9);
      expect(Math.abs(mesh.positions[i + 1] ?? 9)).toBeLessThanOrEqual(b + 1e-9);
      expect(Math.abs(mesh.positions[i + 2] ?? 9)).toBeLessThanOrEqual(c + 1e-9);
    }
  });

  it("crowns the top face: the centre rises above the edges", () => {
    const mesh = softBlockMesh({ halfSize: [0.5, 0.2, 0.5], exponent: 0.4, crown: 0.2, lean: 0, segments: SEGMENTS });
    let topCentre = -Infinity;
    let topEdge = -Infinity;
    for (let i = 0; i < mesh.positions.length; i += 3) {
      const x = mesh.positions[i] ?? 0;
      const y = mesh.positions[i + 1] ?? 0;
      const z = mesh.positions[i + 2] ?? 0;
      if (Math.abs(x) < 0.05 && Math.abs(z) < 0.05) topCentre = Math.max(topCentre, y);
      if (Math.abs(x) > 0.45 && Math.abs(z) > 0.45) topEdge = Math.max(topEdge, y);
    }
    expect(topCentre).toBeGreaterThan(topEdge);
    expect(topCentre).toBeGreaterThan(0.2);
  });

  it("leans the top of a backrest toward -x when lean is negative", () => {
    const mesh = softBlockMesh({ halfSize: [0.15, 0.4, 1.0], exponent: 0.3, crown: 0, lean: -0.2, segments: SEGMENTS });
    let topX = 0;
    let bottomX = 0;
    for (let i = 0; i < mesh.positions.length; i += 3) {
      const y = mesh.positions[i + 1] ?? 0;
      const x = mesh.positions[i] ?? 0;
      if (y > 0.39) topX = Math.min(topX, x);
      if (y < -0.39) bottomX = Math.min(bottomX, x);
    }
    expect(topX).toBeLessThan(bottomX);
  });
});

describe("piping equator", () => {
  it("returns a closed loop of the requested length at the equator", () => {
    const loop = equatorLoop(0.46, 0.6, 0.36, 48, 0.02);
    expect(loop.length).toBe(48);
    for (const [, y] of loop) expect(y).toBe(0);
  });

  it("sits on the cushion surface (slightly outside it), so the seam does not float or sink", () => {
    const [a, , c] = [0.46, 0, 0.6];
    for (const [x, , z] of equatorLoop(a, c, 0.36, 48, 0.02)) {
      // Superellipse check: (|x/a|^(1/e))^2 + (|z/c|^(1/e))^2 is 1 on the surface, for the offset loop scaled by 1.02.
      const u = Math.abs(x / (a * 1.02)) ** (1 / 0.36);
      const v = Math.abs(z / (c * 1.02)) ** (1 / 0.36);
      const value = u * u + v * v;
      expect(value).toBeCloseTo(1, 1);
    }
  });
});
