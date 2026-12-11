import { describe, expect, it } from "vitest";
import {
  DEFAULT_SIMULATED_HOUR,
  ENVIRONMENT_PRESETS,
  daylightAt,
  dayPhase,
  environmentAt,
  formatSimulatedHour,
  normalizeHour,
  presetForHour,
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
