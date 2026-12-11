import { describe, expect, it, vi } from "vitest";
import {
  QUALITY_LEVELS,
  QUALITY_PROFILES,
  QUALITY_STORAGE_KEY,
  isQualitySetting,
  readQualitySetting,
  resolveQuality,
  writeQualitySetting,
} from "./livingQuality";
import { detailFor, DETAIL_SEGMENTS, OVERVIEW_SEGMENTS, segmentsFor } from "./livingLod";

const DESKTOP = { hardwareConcurrency: 8, deviceMemory: 8, coarsePointer: false };

describe("quality presets", () => {
  it("orders the levels from the lightest to the heaviest", () => {
    const low = QUALITY_PROFILES.low;
    const high = QUALITY_PROFILES.high;
    expect(low.shadowMapSize).toBeLessThan(high.shadowMapSize);
    expect(low.devicePixelRatio[1]).toBeLessThan(high.devicePixelRatio[1]);
    expect(low.contactShadows).toBe(false);
    expect(high.contactShadows).toBe(true);
  });

  it("gives every level a pixel ratio range that starts at 1, so low DPI screens stay sharp at the minimum", () => {
    for (const level of QUALITY_LEVELS) {
      expect(QUALITY_PROFILES[level].devicePixelRatio[0]).toBe(1);
    }
  });

  it("uses the procedural twin at low, the GLB inside the inspected room at medium, and the GLB everywhere at high", () => {
    expect(QUALITY_PROFILES.low.assets).toBe("procedural");
    expect(QUALITY_PROFILES.medium.assets).toBe("inspected-room");
    expect(QUALITY_PROFILES.high.assets).toBe("always");
  });
});

describe("resolveQuality", () => {
  it("returns an explicit choice unchanged, whatever the device", () => {
    expect(resolveQuality("high", { coarsePointer: true, hardwareConcurrency: 2 })).toBe("high");
    expect(resolveQuality("low", DESKTOP)).toBe("low");
  });

  it("picks medium for an automatic desktop", () => {
    expect(resolveQuality("auto", DESKTOP)).toBe("medium");
  });

  it("picks low for automatic on a touch device, a device with few cores, or a device with little memory", () => {
    expect(resolveQuality("auto", { ...DESKTOP, coarsePointer: true })).toBe("low");
    expect(resolveQuality("auto", { ...DESKTOP, hardwareConcurrency: 4 })).toBe("low");
    expect(resolveQuality("auto", { ...DESKTOP, deviceMemory: 4 })).toBe("low");
  });

  it("keeps medium when the browser reports no device signals, so a missing value is not read as weak", () => {
    expect(resolveQuality("auto", { coarsePointer: false })).toBe("medium");
  });

  it("never picks high automatically", () => {
    const signals = [DESKTOP, { coarsePointer: false, hardwareConcurrency: 32, deviceMemory: 64 }];
    for (const s of signals) expect(resolveQuality("auto", s)).not.toBe("high");
  });
});

describe("stored quality choice", () => {
  it("accepts only the known settings", () => {
    expect(isQualitySetting("auto")).toBe(true);
    expect(isQualitySetting("medium")).toBe(true);
    expect(isQualitySetting("ultra")).toBe(false);
    expect(isQualitySetting(null)).toBe(false);
  });

  it("falls back to automatic when nothing valid is stored", () => {
    const storage = { getItem: vi.fn(() => "<script>") };
    expect(readQualitySetting(storage)).toBe("auto");
    expect(readQualitySetting(null)).toBe("auto");
    expect(storage.getItem).toHaveBeenCalledWith(QUALITY_STORAGE_KEY);
  });

  it("reads a valid stored choice", () => {
    expect(readQualitySetting({ getItem: () => "high" })).toBe("high");
  });

  it("falls back to automatic when storage throws, for example in private browsing", () => {
    expect(
      readQualitySetting({
        getItem: () => {
          throw new Error("denied");
        },
      }),
    ).toBe("auto");
  });

  it("writes the choice and ignores a storage that refuses it", () => {
    const setItem = vi.fn();
    writeQualitySetting({ setItem }, "low");
    expect(setItem).toHaveBeenCalledWith(QUALITY_STORAGE_KEY, "low");
    expect(() =>
      writeQualitySetting(
        {
          setItem: () => {
            throw new Error("quota");
          },
        },
        "low",
      ),
    ).not.toThrow();
  });
});

describe("level of detail", () => {
  it("details the inspected room whatever the preset", () => {
    expect(detailFor("lh-master", "lh-master", QUALITY_PROFILES.low)).toBe("detail");
  });

  it("uses the preset's distant level for every other room, and for every room when nothing is inspected", () => {
    expect(detailFor("lh-guest", "lh-master", QUALITY_PROFILES.low)).toBe("overview");
    expect(detailFor("lh-guest", null, QUALITY_PROFILES.high)).toBe("detail");
    expect(detailFor("lh-guest", null, QUALITY_PROFILES.medium)).toBe("overview");
  });

  it("maps each level to a segment table with fewer segments in the overview", () => {
    expect(segmentsFor("detail")).toBe(DETAIL_SEGMENTS);
    expect(segmentsFor("overview")).toBe(OVERVIEW_SEGMENTS);
    expect(OVERVIEW_SEGMENTS.soft[0]).toBeLessThan(DETAIL_SEGMENTS.soft[0]);
    expect(OVERVIEW_SEGMENTS.sphere[0]).toBeLessThan(DETAIL_SEGMENTS.sphere[0]);
  });
});
