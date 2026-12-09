import { describe, expect, it } from "vitest";
import type { DeviceView, SceneRun, SceneStep } from "../api/types";
import {
  addStep,
  defaultValueFor,
  draftProblem,
  MAX_SCENE_STEPS,
  moveStep,
  removeStep,
  runSummary,
  scriptableCapabilities,
  stepReasonText,
  valueProblem,
} from "./sceneDraft";

const light: SceneStep = { device_id: "dev-living-light", capability: "on_off", value: true };
const ac: SceneStep = { device_id: "dev-living-ac", capability: "target_temperature", value: 26 };

function device(kinds: DeviceView["capabilities"][number]["kind"][]): DeviceView {
  return {
    id: "dev-x",
    name: "Thiết bị",
    type: "light",
    room_id: "room-x",
    manufacturer: "",
    model: "",
    gateway: "simulator",
    placement: null,
    connectivity: "online",
    last_seen: null,
    capabilities: kinds.map((kind) => ({
      kind,
      status: "confirmed",
      value: null,
      source: null,
      observed_at: null,
      pending_value: null,
      pending_command_id: null,
      quality_reason: null,
    })),
  };
}

describe("scriptable capabilities", () => {
  it("offers commands but leaves sensor readings out", () => {
    const sensorAndCommand = device(["temperature", "on_off", "humidity"]);
    expect(scriptableCapabilities(sensorAndCommand)).toEqual(["on_off"]);
  });

  it("keeps the device's own capability order", () => {
    expect(scriptableCapabilities(device(["hvac_mode", "target_temperature"]))).toEqual([
      "hvac_mode",
      "target_temperature",
    ]);
  });
});

describe("values", () => {
  it("starts each capability on a valid value", () => {
    expect(defaultValueFor("on_off")).toBe(true);
    expect(defaultValueFor("brightness")).toBe(1);
    expect(defaultValueFor("hvac_mode")).toBe("cool");
    expect(defaultValueFor("lock")).toBe("locked");
  });

  it("rejects numbers outside the bounds and non-numeric input", () => {
    expect(valueProblem("target_temperature", 31)).toMatch(/16 đến 30/);
    expect(valueProblem("target_temperature", 15.5)).toMatch(/16 đến 30/);
    expect(valueProblem("position", 50)).toBeNull();
    expect(valueProblem("position", "50")).toMatch(/con số/);
  });

  it("accepts only listed options for choices", () => {
    expect(valueProblem("hvac_mode", "heat")).toMatch(/danh sách/);
    expect(valueProblem("lock", "unlocked")).toBeNull();
  });
});

describe("draft", () => {
  it("requires a name and at least one step, and names the failing step", () => {
    expect(draftProblem("  ", [light])).toMatch(/tên cảnh/i);
    expect(draftProblem("Đi ngủ", [])).toMatch(/ít nhất một bước/);
    expect(draftProblem("Đi ngủ", [light, { ...ac, value: 99 }])).toMatch(/Bước 2/);
    expect(draftProblem("Đi ngủ", [light, ac])).toBeNull();
  });

  it("never grows past the step limit", () => {
    const full = Array.from({ length: MAX_SCENE_STEPS }, () => light);
    expect(addStep(full, light)).toHaveLength(MAX_SCENE_STEPS);
  });

  it("moves, removes and keeps the order of steps", () => {
    const steps = [light, ac];
    expect(moveStep(steps, 1, -1)).toEqual([ac, light]);
    expect(moveStep(steps, 0, -1)).toEqual(steps);
    expect(removeStep(steps, 0)).toEqual([ac]);
    expect(steps).toEqual([light, ac]);
  });
});

describe("run results", () => {
  const base: SceneRun = {
    id: "run-1",
    home_id: "home-demo",
    scene_id: "scene-1",
    scene_name: "Đi ngủ",
    status: "stopped",
    actor_id: "user-owner",
    origin: "ui",
    idempotency_key: null,
    started_at: "2026-12-08T09:00:00Z",
    finished_at: "2026-12-08T09:00:05Z",
    verified: 1,
    total: 3,
    steps: [
      { ...light, position: 1, device_name: "Đèn", status: "succeeded", command_id: "c1", reason: null },
      { ...ac, position: 2, device_name: "Điều hòa", status: "stopped", command_id: "c2", reason: "NOT_VERIFIED" },
      { ...light, position: 3, device_name: "Đèn", status: "not_run", command_id: null, reason: null },
    ],
  };

  it("says where a stopped run stopped", () => {
    expect(runSummary(base)).toBe("Đã xác minh 1/3 bước, dừng ở bước 2");
  });

  it("reports a fully verified run", () => {
    expect(runSummary({ ...base, status: "succeeded", verified: 3 })).toBe("Đã xác minh 3/3 bước");
  });

  it("translates known reason codes and keeps unknown ones visible", () => {
    expect(stepReasonText("NOT_VERIFIED")).toMatch(/thời gian chờ/);
    expect(stepReasonText("SOMETHING_NEW")).toBe("SOMETHING_NEW");
    expect(stepReasonText(null)).toBeNull();
  });
});
