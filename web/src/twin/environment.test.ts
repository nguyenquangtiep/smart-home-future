import { describe, expect, it } from "vitest";
import {
  DEFAULT_SIMULATED_HOUR,
  ENVIRONMENT_PRESETS,
  SUN_DISTANCE,
  SUN_NOON_OFFSET,
  approachHour,
  daylightAt,
  dayPhase,
  environmentAt,
  formatSimulatedHour,
  hoursSettled,
  normalizeHour,
  presetForHour,
  relativeLuma,
  sunElevationAt,
} from "./environment";

describe("simulated day/night clock", () => {
  it("wraps any hour into [0, 24)", () => {
    expect(normalizeHour(25)).toBe(1);
    expect(normalizeHour(-1)).toBe(23);
    expect(normalizeHour(0)).toBe(0);
  });

  it("assigns the four demonstration phases", () => {
    expect(dayPhase(7)).toBe("morning");
    expect(dayPhase(12)).toBe("midday");
    expect(dayPhase(17)).toBe("evening");
    expect(dayPhase(22)).toBe("night");
    expect(dayPhase(3)).toBe("night");
  });

  it("has no daylight at night and full daylight at solar noon", () => {
    expect(daylightAt(0)).toBe(0);
    expect(daylightAt(5.5)).toBe(0);
    expect(daylightAt(18)).toBe(0);
    expect(daylightAt(12)).toBeCloseTo(1, 10);
    expect(daylightAt(9)).toBeGreaterThan(0);
    expect(daylightAt(9)).toBeLessThan(1);
  });

  it("keeps the default midday values equal to the original scene constants", () => {
    const midday = environmentAt(DEFAULT_SIMULATED_HOUR);
    expect(midday.ambientIntensity).toBeCloseTo(1.5, 10);
    expect(midday.sunIntensity).toBeCloseTo(1, 10);
    expect(midday.fillIntensity).toBeCloseTo(0.5, 10);
    expect(midday.skyColor).toBe("#f3efe8");
  });

  it("dims the scene at night without turning it black", () => {
    const night = environmentAt(0);
    expect(night.phase).toBe("night");
    expect(night.sunIntensity).toBe(0);
    expect(night.ambientIntensity).toBeCloseTo(0.3, 10);
    expect(night.fillIntensity).toBeCloseTo(0.1, 10);
    expect(night.skyColor).toBe("#1b2437");
  });

  it("brightens monotonically from night to midday", () => {
    const ambient = [6.5, 8, 10, 12].map((hour) => environmentAt(hour).ambientIntensity);
    const pairs = ambient.slice(1).map((value, index) => [ambient[index], value] as const);
    for (const [previous, next] of pairs) expect(next).toBeGreaterThan(previous ?? Number.NEGATIVE_INFINITY);
  });

  it("returns a 7-character hex sky colour for every hour", () => {
    for (let hour = 0; hour < 24; hour += 0.5) {
      expect(environmentAt(hour).skyColor).toMatch(/^#[0-9a-f]{6}$/);
    }
  });
});

describe("simulated time presets", () => {
  it("offers morning, noon, sunset and night, each in a different phase or light level", () => {
    const hours = ENVIRONMENT_PRESETS.map((preset) => preset.hour);
    expect(new Set(hours).size).toBe(4);
    expect(ENVIRONMENT_PRESETS.map((preset) => dayPhase(preset.hour))).toEqual([
      "morning",
      "midday",
      "evening",
      "night",
    ]);
  });

  it("orders the presets by daylight so the sunset preset is dimmer than noon", () => {
    const daylightOf = (id: (typeof ENVIRONMENT_PRESETS)[number]["id"]): number => {
      const preset = ENVIRONMENT_PRESETS.find((item) => item.id === id);
      return preset ? environmentAt(preset.hour).daylight : Number.NaN;
    };
    expect(daylightOf("noon")).toBeGreaterThan(daylightOf("morning"));
    expect(daylightOf("sunset")).toBeLessThan(daylightOf("morning"));
    expect(daylightOf("night")).toBe(0);
  });

  it("formats the simulated clock as HH:MM, including values that round up to the next hour", () => {
    expect(formatSimulatedHour(17.5)).toBe("17:30");
    expect(formatSimulatedHour(8)).toBe("08:00");
    expect(formatSimulatedHour(23.999)).toBe("00:00");
    expect(formatSimulatedHour(-0.5)).toBe("23:30");
  });

  it("finds the preset only when the hour matches one exactly", () => {
    expect(presetForHour(12)).toBe("noon");
    expect(presetForHour(12.5)).toBeNull();
    expect(presetForHour(36)).toBe("noon");
  });
});

describe("shared lighting model: sun", () => {
  it("places the noon sun exactly where the approved scene placed it", () => {
    const noon = environmentAt(12);
    const [x, y, z] = noon.sunDirection.map((component) => component * SUN_DISTANCE);
    expect(x).toBeCloseTo(SUN_NOON_OFFSET[0], 9);
    expect(y).toBeCloseTo(SUN_NOON_OFFSET[1], 9);
    expect(z).toBeCloseTo(SUN_NOON_OFFSET[2], 9);
    expect(Math.hypot(...noon.sunDirection)).toBeCloseTo(1, 10);
  });

  it("keeps the noon sun white and at its highest elevation", () => {
    expect(environmentAt(12).sunColor).toBe("#ffffff");
    expect(sunElevationAt(12)).toBeGreaterThan(sunElevationAt(8));
    expect(sunElevationAt(12)).toBeGreaterThan(sunElevationAt(17.5));
  });

  it("lowers the sun in the morning and at sunset, so the shadows are longer than at noon", () => {
    expect(environmentAt(8).sunElevationDeg).toBeGreaterThan(0);
    expect(environmentAt(8).sunElevationDeg).toBeLessThan(environmentAt(12).sunElevationDeg);
    expect(environmentAt(17.5).sunElevationDeg).toBeLessThan(environmentAt(8).sunElevationDeg);
    expect(environmentAt(17.5).sunElevationDeg).toBeGreaterThan(0);
  });

  it("makes the sunset sun warmer than the morning and midday sun", () => {
    const blueOf = (hex: string) => parseInt(hex.slice(5, 7), 16);
    expect(blueOf(environmentAt(17.5).sunColor)).toBeLessThan(blueOf(environmentAt(8).sunColor));
    expect(blueOf(environmentAt(12).sunColor)).toBe(255);
  });

  it("puts the sun below the horizon at night and gives it no intensity", () => {
    for (const hour of [20, 22, 0, 3]) {
      const night = environmentAt(hour);
      expect(night.sunElevationDeg).toBeLessThan(0);
      expect(night.sunDirection[1]).toBeLessThan(0);
      expect(night.sunIntensity).toBe(0);
      expect(night.windowLightFactor).toBe(0);
    }
  });
});

describe("shared lighting model: night and daytime contributions", () => {
  it("removes the image-based light at night and keeps the full value at midday", () => {
    expect(environmentAt(22).environmentIntensity).toBeLessThan(0.5);
    expect(environmentAt(12).environmentIntensity).toBe(1);
  });

  it("gives the sky light a cool colour at night and the neutral colour by day", () => {
    expect(environmentAt(22).ambientColor).not.toBe("#ffffff");
    expect(environmentAt(12).ambientColor).toBe("#ffffff");
  });

  it("darkens the exterior so that night is far darker than midday", () => {
    const day = environmentAt(12).exteriorBrightness;
    const night = environmentAt(22).exteriorBrightness;
    expect(day).toBeGreaterThan(0.6);
    expect(night).toBeLessThan(0.35);
    expect(night).toBeGreaterThan(0);
  });

  it("derives the exterior brightness from the tint, so the two cannot disagree", () => {
    for (const hour of [0, 6, 8, 12, 17.5, 22]) {
      const env = environmentAt(hour);
      expect(env.exteriorBrightness).toBeCloseTo(relativeLuma(env.exteriorTint), 10);
    }
  });

  it("keeps the window fill following daylight and not the sun direction", () => {
    expect(environmentAt(12).windowLightFactor).toBeCloseTo(1, 10);
    expect(environmentAt(8).windowLightFactor).toBeCloseTo(0.5, 10);
  });
});

describe("continuous transitions", () => {
  // Bounds come from the largest slope of each curve: the sun climbs at most 11.8 degrees per hour, so a 0.05 h
  // step moves it by at most 0.6 degrees. Dawn and dusk blend the sky over 14 degrees with a smoothstep, which
  // gives a steepest change of 0.063 per 0.05 h in the blend, so the exterior changes by at most about 0.06.
  it("changes every lighting value by a bounded step over a small time step (no jumps at any boundary)", () => {
    const bounds = {
      sunIntensity: 0.05,
      environmentIntensity: 0.1,
      ambientIntensity: 0.1,
      windowLightFactor: 0.05,
      exteriorBrightness: 0.07,
      sunElevationDeg: 0.6,
    } as const;
    for (const [key, bound] of Object.entries(bounds) as [keyof typeof bounds, number][]) {
      for (let hour = 0; hour < 24; hour += 0.05) {
        const a = environmentAt(hour)[key];
        const b = environmentAt(hour + 0.05)[key];
        expect(Math.abs(b - a), `${key} at ${hour.toFixed(2)}`).toBeLessThan(bound);
      }
    }
  });

  it("is continuous across midnight", () => {
    const before = environmentAt(23.999);
    const after = environmentAt(0);
    expect(Math.abs(before.sunElevationDeg - after.sunElevationDeg)).toBeLessThan(0.01);
    expect(Math.abs(before.environmentIntensity - after.environmentIntensity)).toBeLessThan(0.001);
    expect(before.skyColor).toBe(after.skyColor);
  });

  it("is continuous at sunrise and sunset", () => {
    for (const boundary of [6, 18]) {
      const below = environmentAt(boundary - 0.01);
      const above = environmentAt(boundary + 0.01);
      expect(Math.abs(below.sunIntensity - above.sunIntensity)).toBeLessThan(0.01);
      // 0.02 h at the steepest point of the sun curve (sunrise and sunset) is about 0.24 degrees.
      expect(Math.abs(below.sunElevationDeg - above.sunElevationDeg)).toBeLessThan(0.3);
    }
  });

  it("uses only valid hex colours for every hour", () => {
    for (let hour = 0; hour < 24; hour += 0.25) {
      const env = environmentAt(hour);
      for (const colour of [env.sunColor, env.ambientColor, env.exteriorTint, env.skyColor]) {
        expect(colour).toMatch(/^#[0-9a-f]{6}$/);
      }
    }
  });
});

describe("time transition helpers", () => {
  it("moves across midnight along the shorter way instead of through the whole day", () => {
    expect(approachHour(23.5, 0.5, 0.5)).toBeCloseTo(0, 10);
    expect(approachHour(0.5, 23.5, 1)).toBeCloseTo(23.5, 10);
  });

  it("jumps straight to the target at fraction 1 and does not move at fraction 0", () => {
    expect(approachHour(8, 22, 1)).toBeCloseTo(22, 10);
    expect(approachHour(8, 22, 0)).toBeCloseTo(8, 10);
    expect(approachHour(8, 22, 2)).toBeCloseTo(22, 10);
  });

  it("reports settled only when the hours agree within tolerance around the clock", () => {
    expect(hoursSettled(23.999, 0)).toBe(true);
    expect(hoursSettled(8, 8.5)).toBe(false);
    expect(hoursSettled(12, 12.005)).toBe(true);
  });
});
