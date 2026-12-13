import { describe, expect, it } from "vitest";
import { SCREEN_TEXTURE_HEIGHT, SCREEN_TEXTURE_WIDTH, TELEVISION_SCREEN_SIZE, drawScreenScene, ridgeHeight } from "./livingScreenContent";

describe("television screen picture", () => {
  it("uses a canvas with the same aspect ratio as the screen plane, so the picture is not stretched", () => {
    const planeAspect = TELEVISION_SCREEN_SIZE[0] / TELEVISION_SCREEN_SIZE[1];
    expect(SCREEN_TEXTURE_WIDTH / SCREEN_TEXTURE_HEIGHT).toBeCloseTo(planeAspect, 2);
  });

  it("keeps every ridge point within base ± amplitude", () => {
    for (let step = 0; step <= 200; step += 1) {
      const y = ridgeHeight(step / 200, 0.6, 0.1, 0.4);
      expect(y).toBeGreaterThanOrEqual(0.5 - 1e-9);
      expect(y).toBeLessThanOrEqual(0.7 + 1e-9);
    }
  });

  it("draws the same outline every time, so the picture never changes between renders", () => {
    expect(ridgeHeight(0.37, 0.62, 0.1, 0.4)).toBe(ridgeHeight(0.37, 0.62, 0.1, 0.4));
  });

  it("draws the sky first and the lake last, so the lake sits in front of the hills", () => {
    const calls: string[] = [];
    const gradient = { addColorStop: () => undefined } as unknown as CanvasGradient;
    const context = {
      fillStyle: "",
      fillRect: (_x: number, y: number) => calls.push(`rect:${y > 0 ? "lower" : "upper"}`),
      beginPath: () => calls.push("path"),
      moveTo: () => undefined,
      lineTo: () => undefined,
      closePath: () => undefined,
      fill: () => calls.push("fill"),
      ellipse: () => calls.push("ellipse"),
      createLinearGradient: () => gradient,
      createRadialGradient: () => gradient,
    };
    drawScreenScene(context, SCREEN_TEXTURE_WIDTH, SCREEN_TEXTURE_HEIGHT);
    expect(calls[0]).toBe("rect:upper");
    expect(calls.at(-1)).toBe("rect:lower");
    expect(calls).toContain("ellipse");
  });
});
