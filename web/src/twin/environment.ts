// Simulated day/night environment for the 3D twin. Pure functions, so the rules are tested without
// WebGL. This is a DEMONSTRATION clock, not a weather or daylight measurement: nothing here reads
// an external sensor or a real location, and the UI must label it as simulated.

export type DayPhase = "morning" | "midday" | "evening" | "night";

/** Hour of the simulated clock, 0 <= hour < 24. Midday (12:00) is the reference daylight. */
export const DEFAULT_SIMULATED_HOUR = 12;

const SUNRISE_HOUR = 6;
const SUNSET_HOUR = 18;

const DAY_SKY = "#f3efe8";
const NIGHT_SKY = "#1b2437";

export interface Environment {
  hour: number;
  phase: DayPhase;
  /** 0 at night, 1 at solar noon. Scales every natural-light value below. */
  daylight: number;
  /** Intensity of the sun-like key light (castShadow light). */
  sunIntensity: number;
  /** Intensity of the soft fill light that is not the sun. */
  fillIntensity: number;
  /** Intensity of the hemisphere (sky/ground ambient) light. */
  ambientIntensity: number;
  /** Scene background colour, a hex string. */
  skyColor: string;
}

/** Normalises any number to a simulated hour in [0, 24). */
export function normalizeHour(hour: number): number {
  const wrapped = hour % 24;
  return wrapped < 0 ? wrapped + 24 : wrapped;
}

/** Phase boundaries: morning 05-11, midday 11-16, evening 16-20, night 20-05. */
export function dayPhase(hour: number): DayPhase {
  const h = normalizeHour(hour);
  if (h >= 20 || h < 5) return "night";
  if (h < 11) return "morning";
  if (h < 16) return "midday";
  return "evening";
}

/** Daylight from sunrise to sunset follows a half sine; it is exactly 0 outside those hours. */
export function daylightAt(hour: number): number {
  const h = normalizeHour(hour);
  if (h <= SUNRISE_HOUR || h >= SUNSET_HOUR) return 0;
  return Math.sin((Math.PI * (h - SUNRISE_HOUR)) / (SUNSET_HOUR - SUNRISE_HOUR));
}

function mix(from: number, to: number, t: number): number {
  return from + (to - from) * t;
}

function mixHex(from: string, to: string, t: number): string {
  const channel = (hex: string, offset: number) => parseInt(hex.slice(offset, offset + 2), 16);
  const parts = [1, 3, 5].map((offset) =>
    Math.round(mix(channel(from, offset), channel(to, offset), t)).toString(16).padStart(2, "0"),
  );
  return `#${parts.join("")}`;
}

/**
 * Lighting for the simulated hour. At midday the values equal the scene's original constants
 * (ambient 1.5, sun 1.0, fill 0.5, day sky), so the default view is unchanged.
 */
export function environmentAt(hour: number): Environment {
  const normalized = normalizeHour(hour);
  const daylight = daylightAt(normalized);
  return {
    hour: normalized,
    phase: dayPhase(normalized),
    daylight,
    sunIntensity: daylight,
    fillIntensity: mix(0.1, 0.5, daylight),
    ambientIntensity: mix(0.3, 1.5, daylight),
    skyColor: mixHex(NIGHT_SKY, DAY_SKY, daylight),
  };
}

/** Named demonstration times for the time control. Each preset is a simulated hour, not a measurement. */
export const ENVIRONMENT_PRESETS = [
  { id: "morning", label: "Sáng", hour: 8 },
  { id: "noon", label: "Trưa", hour: 12 },
  { id: "sunset", label: "Hoàng hôn", hour: 17.5 },
  { id: "night", label: "Đêm", hour: 22 },
] as const;

export type EnvironmentPresetId = (typeof ENVIRONMENT_PRESETS)[number]["id"];

/** "07:30"-style text for the simulated clock, shown next to the time control. */
export function formatSimulatedHour(hour: number): string {
  const normalized = normalizeHour(hour);
  const hours = Math.floor(normalized);
  const minutes = Math.round((normalized - hours) * 60);
  const carry = minutes === 60 ? 1 : 0;
  const displayHour = (hours + carry) % 24;
  const displayMinutes = minutes === 60 ? 0 : minutes;
  return `${String(displayHour).padStart(2, "0")}:${String(displayMinutes).padStart(2, "0")}`;
}

/** The preset whose hour equals the given hour, or null when the slider is between presets. */
export function presetForHour(hour: number): EnvironmentPresetId | null {
  const match = ENVIRONMENT_PRESETS.find((preset) => preset.hour === normalizeHour(hour));
  return match ? match.id : null;
}
