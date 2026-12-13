import { describe, expect, it } from "vitest";
import type { PreferenceItem } from "../api/types";
import { isSteppedValue, preferenceStatusLabel } from "./preferences";

const comfort: PreferenceItem = {
  key: "climate.comfort_temperature_c",
  label: "Nhiệt độ điều hòa ưa thích",
  unit: "°C",
  minimum: 16,
  maximum: 30,
  step: 0.5,
  status: "unset",
  value: null,
  version: null,
  updated_at: null,
  expires_at: null,
};

describe("preferences", () => {
  it("accepts values on the device grid and refuses the rest", () => {
    expect(isSteppedValue(22.5, comfort)).toBe(true);
    expect(isSteppedValue(16, comfort)).toBe(true);
    expect(isSteppedValue(22.3, comfort)).toBe(false);
    expect(isSteppedValue(15.5, comfort)).toBe(false);
    expect(isSteppedValue(Number.NaN, comfort)).toBe(false);
  });

  it("labels every status in Vietnamese", () => {
    expect(preferenceStatusLabel("active")).toBe("Đang dùng");
    expect(preferenceStatusLabel("disabled")).toBe("Đang tắt");
    expect(preferenceStatusLabel("expired")).toBe("Hết hạn, không dùng");
    expect(preferenceStatusLabel("unset")).toBe("Chưa đặt");
  });
});
