import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { LIVING_HOME } from "./houseModel";
import { floorsShown, livingConfig, parseFloorView, parseHouseChoice, roomVisibleInView } from "./housePreview";

describe("house choice", () => {
  it("defaults to Legacy Home for missing or unknown values", () => {
    expect(parseHouseChoice(null)).toBe("legacy");
    expect(parseHouseChoice(undefined)).toBe("legacy");
    expect(parseHouseChoice("LIVING")).toBe("legacy");
    expect(parseHouseChoice({ choice: "living" })).toBe("legacy");
  });

  it("accepts Living Home and returns its configuration", () => {
    expect(parseHouseChoice("living")).toBe("living");
    expect(livingConfig("living")).toBe(LIVING_HOME);
    expect(livingConfig("legacy")).toBeNull();
  });
});

describe("floor view", () => {
  it("falls back to overview for unknown values", () => {
    expect(parseFloorView("basement")).toBe("overview");
    expect(parseFloorView("upper")).toBe("upper");
  });

  it("shows one floor for ground and upper views, both for overview", () => {
    expect(floorsShown(LIVING_HOME, "overview")).toHaveLength(2);
    expect(floorsShown(LIVING_HOME, "ground")).toEqual(["living-ground"]);
    expect(floorsShown(LIVING_HOME, "upper")).toEqual(["living-upper"]);
  });
});

describe("room selection", () => {
  it("keeps a room only while its floor is shown", () => {
    expect(roomVisibleInView(LIVING_HOME, "lh-living", "ground")).toBe(true);
    expect(roomVisibleInView(LIVING_HOME, "lh-living", "upper")).toBe(false);
    expect(roomVisibleInView(LIVING_HOME, "lh-master", "upper")).toBe(true);
    expect(roomVisibleInView(LIVING_HOME, "lh-master", "overview")).toBe(true);
  });

  it("rejects a stale or unknown room id", () => {
    expect(roomVisibleInView(LIVING_HOME, "dev-living-light", "overview")).toBe(false);
    expect(roomVisibleInView(LIVING_HOME, "room-living", "overview")).toBe(false);
  });
});

describe("Living Home preview isolation", () => {
  // The preview has no device data. These modules must not read or send legacy device identifiers,
  // so a click in the Living House can never reach a device of the legacy home.
  const previewSources = ["./LivingHouse3D.tsx", "./LivingPlan2D.tsx"];

  it.each(previewSources)("%s does not import device types or the device API", (path) => {
    const source = readFileSync(new URL(path, import.meta.url), "utf8");
    expect(source).not.toMatch(/DeviceView|DeviceDrawer|api\/client|\bdevices\b/);
  });
});
