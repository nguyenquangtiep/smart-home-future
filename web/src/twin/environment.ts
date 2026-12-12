// Simulated day/night environment for the 3D twin. Pure functions, so the rules are tested without
// WebGL. This is a DEMONSTRATION clock, not a weather or daylight measurement: nothing here reads
// an external sensor or a real location, and the UI must label it as simulated.
//
// Sun model (illustrative, NOT geographically calculated): the sun's azimuth is fixed to the approved
// scene's direction (north-east, see SUN_NOON_OFFSET), and only its elevation follows a half sine from
// sunrise (06:00) to sunset (18:00). Noon reproduces the original scene light exactly. There is no latitude,
// date or atmospheric model, so the values must not be cited as astronomical or physical accuracy.
// Simulation time never sends device commands; it only chooses lighting.

export type DayPhase = "morning" | "midday" | "evening" | "night";

/** Hour of the simulated clock, 0 <= hour < 24. Midday (12:00) is the reference daylight. */
export const DEFAULT_SIMULATED_HOUR = 12;

const SUNRISE_HOUR = 6;
const SUNSET_HOUR = 18;

/** Offset of the sun from the house centre at noon (x, y, z in metres), as set in the approved living scene. */
export const SUN_NOON_OFFSET: readonly [number, number, number] = [4, 9, -8];
const SUN_NOON_DISTANCE = Math.hypot(...SUN_NOON_OFFSET);
const SUN_NOON_ELEVATION = Math.atan2(SUN_NOON_OFFSET[1], Math.hypot(SUN_NOON_OFFSET[0], SUN_NOON_OFFSET[2]));
const SUN_HORIZONTAL_LENGTH = Math.hypot(SUN_NOON_OFFSET[0], SUN_NOON_OFFSET[2]);
const SUN_HORIZONTAL_X = SUN_NOON_OFFSET[0] / SUN_HORIZONTAL_LENGTH;
const SUN_HORIZONTAL_Z = SUN_NOON_OFFSET[2] / SUN_HORIZONTAL_LENGTH;

/** Sun elevation (degrees) at which the sky has fully changed from night to day, and back. */
const DAY_BLEND_FROM_DEG = -8;
const DAY_BLEND_TO_DEG = 6;
/** Elevation range over which warm light and sky tones fade out after sunrise and before sunset. */
const WARM_FROM_DEG = 4;
const WARM_TO_DEG = 24;

const DAY_SKY = "#f3efe8";
const NIGHT_SKY = "#1b2437";
const SUNSET_SKY = "#e7cdb6";
const SUNSET_LIGHT = "#ffb37d";
const DAY_TINT = "#ffffff";
const NIGHT_TINT = "#33466b";
const SUNSET_TINT = "#ffe0c4";
/** Colour of the sky light (hemisphere light): white by day, cool blue at night, so dark floors do not look lit. */
const NIGHT_AMBIENT_COLOUR = "#7d92bd";

/** Image-based light at night: a small share of the daytime environment, so the room stays readable. */
const NIGHT_ENVIRONMENT_INTENSITY = 0.3;

export interface Environment {
  hour: number;
  phase: DayPhase;
  /** 0 at night, 1 at solar noon. Scales the sun and the window light. */
  daylight: number;
  /** Sun elevation above the horizon in degrees. Negative means below the horizon (night). Illustrative. */
  sunElevationDeg: number;
  /** Unit vector from the house centre towards the sun. Its y component is negative when the sun is below ground. */
  sunDirection: readonly [number, number, number];
  /** Intensity of the sun-like key light (castShadow light). Zero when the sun is below the horizon. */
  sunIntensity: number;
  /** Colour of the sun-like key light, a hex string. White at noon, warmer when the sun is low. */
  sunColor: string;
  /** Intensity of the soft fill light that is not the sun. */
  fillIntensity: number;
  /** Intensity of the hemisphere (sky/ground ambient) light. */
  ambientIntensity: number;
  /** 0 to 1. Share of the daytime image-based light (reflections and environment ambient) that is active. */
  environmentIntensity: number;
  /** 0 to 1. Multiplier for light that enters through the window (window fill). Follows daylight, never the sun direction. */
  windowLightFactor: number;
  /** Scene background colour, a hex string. */
  skyColor: string;
  /** Colour of the sky light (hemisphere light): white by day, cool blue at night. */
  ambientColor: string;
  /** Multiplier colour for the exterior textures: white by day, a cool dark blue at night, warm near the horizon. */
  exteriorTint: string;
  /** 0 to 1. Relative luminance of exteriorTint: how bright the exterior looks behind the glass. Derived from the tint. */
  exteriorBrightness: number;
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

/**
 * Sun elevation in degrees. The same half sine as daylight, but signed: it continues below the horizon through the
 * night, so it is continuous across midnight (a full 24-hour sine, period 24 h). Illustrative, not astronomical.
 */
export function sunElevationAt(hour: number): number {
  const h = normalizeHour(hour);
  const angle = (Math.PI * (h - SUNRISE_HOUR)) / (SUNSET_HOUR - SUNRISE_HOUR);
  return (SUN_NOON_ELEVATION * 180) / Math.PI * Math.sin(angle);
}

/** Unit vector from the house centre towards the sun for a sun elevation in degrees. */
export function sunDirectionAt(elevationDeg: number): readonly [number, number, number] {
  const elevation = (elevationDeg * Math.PI) / 180;
  const horizontal = Math.cos(elevation);
  return [horizontal * SUN_HORIZONTAL_X, Math.sin(elevation), horizontal * SUN_HORIZONTAL_Z];
}

/** Distance from the house centre to the sun in the scene. */
export const SUN_DISTANCE = SUN_NOON_DISTANCE;

/** Smooth 0..1 ramp between two values (Hermite smoothstep), clamped at both ends. */
export function smoothstep(from: number, to: number, value: number): number {
  const t = Math.min(1, Math.max(0, (value - from) / (to - from)));
  return t * t * (3 - 2 * t);
}

function mix(from: number, to: number, t: number): number {
  return from + (to - from) * t;
}

/** Relative luminance (0 to 1) of a hex colour, using Rec. 709 weights on sRGB values. A display measure, not photometry. */
export function relativeLuma(hex: string): number {
  const channel = (offset: number) => parseInt(hex.slice(offset, offset + 2), 16) / 255;
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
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
 * (ambient 1.5, sun 1.0, fill 0.5, day sky, environment 1, sun direction and white light), so the default view is unchanged.
 */
export function environmentAt(hour: number): Environment {
  const normalized = normalizeHour(hour);
  const daylight = daylightAt(normalized);
  const elevation = sunElevationAt(normalized);
  // dayBlend is 1 in full daylight, 0 at night, and passes smoothly through dusk and dawn.
  const dayBlend = smoothstep(DAY_BLEND_FROM_DEG, DAY_BLEND_TO_DEG, elevation);
  // warm is 1 just above the horizon and fades to 0 as the sun climbs (morning, midday) so the colour is only at dawn and dusk.
  const warm = (1 - smoothstep(WARM_FROM_DEG, WARM_TO_DEG, elevation)) * dayBlend;
  const exteriorTint = mixHex(mixHex(NIGHT_TINT, DAY_TINT, dayBlend), SUNSET_TINT, warm * 0.5);
  return {
    hour: normalized,
    phase: dayPhase(normalized),
    daylight,
    sunElevationDeg: elevation,
    sunDirection: sunDirectionAt(elevation),
    sunIntensity: daylight,
    sunColor: mixHex(DAY_TINT, SUNSET_LIGHT, warm),
    fillIntensity: mix(0.1, 0.5, daylight),
    ambientIntensity: mix(0.3, 1.5, daylight),
    environmentIntensity: mix(NIGHT_ENVIRONMENT_INTENSITY, 1, dayBlend),
    windowLightFactor: daylight,
    skyColor: mixHex(mixHex(NIGHT_SKY, DAY_SKY, dayBlend), SUNSET_SKY, warm * 0.6),
    ambientColor: mixHex(NIGHT_AMBIENT_COLOUR, DAY_TINT, dayBlend),
    exteriorTint,
    exteriorBrightness: relativeLuma(exteriorTint),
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

/**
 * One step of a transition from the current displayed hour towards the target, along the shorter way round the
 * 24-hour clock. So a move from 23:30 to 00:30 passes midnight instead of going back through the day.
 * fraction is the share of the remaining distance covered in this step (0 to 1); 1 jumps straight to the target.
 */
export function approachHour(current: number, target: number, fraction: number): number {
  const delta = normalizeHour(target - current + 12) - 12;
  return normalizeHour(current + delta * Math.min(1, Math.max(0, fraction)));
}

/** True when the displayed hour is within the tolerance of the target, along the shorter way round the clock. */
export function hoursSettled(current: number, target: number, toleranceHours = 0.01): boolean {
  const delta = normalizeHour(target - current + 12) - 12;
  return Math.abs(delta) <= toleranceHours;
}
