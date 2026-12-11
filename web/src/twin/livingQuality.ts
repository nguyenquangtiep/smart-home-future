// Rendering quality presets for the Living House. One table holds every setting a preset changes, so the renderer
// reads its choices from a single place. Automatic mode is decided once, from static device signals, when the page
// is opened. It never changes while the page runs, so the picture does not switch between levels on its own. The
// user can always choose a level explicitly. The 2D floor plan does not depend on these settings.

export const QUALITY_LEVELS = ["low", "medium", "high"] as const;
export type QualityLevel = (typeof QUALITY_LEVELS)[number];

export const QUALITY_SETTINGS = ["auto", ...QUALITY_LEVELS] as const;
export type QualitySetting = (typeof QUALITY_SETTINGS)[number];

/** When the custom GLB assets (sofa, plant) are drawn instead of their procedural twins. */
export type AssetPolicy = "procedural" | "inspected-room" | "always";

export interface QualityProfile {
  /** Device pixel ratio range passed to the canvas: [minimum, maximum]. */
  devicePixelRatio: readonly [number, number];
  shadowMapSize: number;
  /** Soft contact shading under floor furniture (the contact decals). */
  contactShadows: boolean;
  /** Furniture outside the inspected room is drawn with simplified geometry when this is "overview". */
  distantDetail: "overview" | "detail";
  assets: AssetPolicy;
  /** Linen and wood textures on furniture. When false, furniture uses flat palette colours. */
  furnitureMaps: boolean;
  antialias: boolean;
}

export const QUALITY_PROFILES: Readonly<Record<QualityLevel, QualityProfile>> = {
  low: {
    devicePixelRatio: [1, 1],
    shadowMapSize: 1024,
    contactShadows: false,
    distantDetail: "overview",
    assets: "procedural",
    furnitureMaps: false,
    antialias: false,
  },
  medium: {
    devicePixelRatio: [1, 1.5],
    shadowMapSize: 2048,
    contactShadows: true,
    distantDetail: "overview",
    assets: "inspected-room",
    furnitureMaps: true,
    antialias: true,
  },
  high: {
    devicePixelRatio: [1, 2],
    shadowMapSize: 2048,
    contactShadows: true,
    distantDetail: "detail",
    assets: "always",
    furnitureMaps: true,
    antialias: true,
  },
};

/** Static signals from the browser. Missing values are treated as capable, so a desktop without them keeps medium. */
export interface DeviceSignals {
  hardwareConcurrency?: number;
  /** Device memory in gigabytes, where the browser reports it. */
  deviceMemory?: number;
  /** True for a touch-first device, such as a phone or a tablet. */
  coarsePointer: boolean;
}

const WEAK_CORES = 4;
const WEAK_MEMORY_GB = 4;

/**
 * The level a setting means on this device. Automatic picks low on a device with few cores, little memory, or a
 * touch screen, and medium otherwise. High is never chosen automatically.
 */
export function resolveQuality(setting: QualitySetting, signals: DeviceSignals): QualityLevel {
  if (setting !== "auto") return setting;
  const fewCores = signals.hardwareConcurrency !== undefined && signals.hardwareConcurrency <= WEAK_CORES;
  const littleMemory = signals.deviceMemory !== undefined && signals.deviceMemory <= WEAK_MEMORY_GB;
  return fewCores || littleMemory || signals.coarsePointer ? "low" : "medium";
}

export const QUALITY_STORAGE_KEY = "smarthome.living.quality";

export function isQualitySetting(value: unknown): value is QualitySetting {
  return typeof value === "string" && (QUALITY_SETTINGS as readonly string[]).includes(value);
}

/** The saved choice, or automatic when nothing valid is saved. A stored value is never trusted without this check. */
export function readQualitySetting(storage: Pick<Storage, "getItem"> | null): QualitySetting {
  if (storage === null) return "auto";
  try {
    const saved = storage.getItem(QUALITY_STORAGE_KEY);
    return isQualitySetting(saved) ? saved : "auto";
  } catch {
    return "auto";
  }
}

export function writeQualitySetting(storage: Pick<Storage, "setItem"> | null, setting: QualitySetting): void {
  if (storage === null) return;
  try {
    storage.setItem(QUALITY_STORAGE_KEY, setting);
  } catch {
    // Private browsing can refuse storage. The choice then lasts only for this page visit.
  }
}
