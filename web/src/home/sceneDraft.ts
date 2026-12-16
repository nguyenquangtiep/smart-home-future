// Pure rules for the scene editor: which capabilities a person can script, the value each one
// takes, and the draft operations. The server validates every value again; these rules only keep
// the editor from offering values the server would refuse.

import type {
  CapabilityKind,
  CommandValue,
  DeviceView,
  Scene,
  SceneRun,
  SceneRunStatus,
  SceneStep,
  SceneStepStatus,
} from "../api/types";

export const MAX_SCENE_STEPS = 20;
export const MAX_SCENE_NAME = 60;

/** Capabilities that a scene may set. Sensor readings are not commands and are left out. */
export const SCRIPTABLE_CAPABILITIES: readonly CapabilityKind[] = [
  "on_off",
  "brightness",
  "position",
  "target_temperature",
  "hvac_mode",
  "lock",
];

export const HVAC_MODE_OPTIONS: readonly string[] = ["cool", "dry", "fan_only", "auto"];
export const LOCK_OPTIONS: readonly string[] = ["locked", "unlocked"];

export type ValueEditor =
  | { kind: "toggle" }
  | { kind: "number"; min: number; max: number; step: number; unit: string }
  | { kind: "choice"; options: readonly string[] };

/** Input control and bounds for one capability, matching the demo devices' ranges. */
export function valueEditorFor(capability: CapabilityKind): ValueEditor {
  switch (capability) {
    case "on_off":
      return { kind: "toggle" };
    case "brightness":
      return { kind: "number", min: 1, max: 100, step: 1, unit: "%" };
    case "position":
      return { kind: "number", min: 0, max: 100, step: 1, unit: "%" };
    case "target_temperature":
      return { kind: "number", min: 16, max: 30, step: 0.5, unit: "°C" };
    case "hvac_mode":
      return { kind: "choice", options: HVAC_MODE_OPTIONS };
    case "lock":
      return { kind: "choice", options: LOCK_OPTIONS };
    default:
      return { kind: "toggle" };
  }
}

export function defaultValueFor(capability: CapabilityKind): CommandValue {
  const editor = valueEditorFor(capability);
  if (editor.kind === "toggle") return true;
  if (editor.kind === "number") return editor.min;
  return editor.options[0] ?? "";
}

/** Capabilities a device offers that a scene may script, in the device's own order. */
export function scriptableCapabilities(device: DeviceView): CapabilityKind[] {
  return device.capabilities
    .map((capability) => capability.kind)
    .filter((kind): kind is CapabilityKind => SCRIPTABLE_CAPABILITIES.includes(kind));
}

/** The problem with a value, or null when the editor accepts it. */
export function valueProblem(capability: CapabilityKind, value: CommandValue): string | null {
  const editor = valueEditorFor(capability);
  if (editor.kind === "toggle") return typeof value === "boolean" ? null : "Chọn bật hoặc tắt";
  if (editor.kind === "choice") {
    return typeof value === "string" && editor.options.includes(value) ? null : "Chọn một giá trị trong danh sách";
  }
  if (typeof value !== "number" || !Number.isFinite(value)) return "Nhập một con số";
  if (value < editor.min || value > editor.max) return `Nhập từ ${editor.min} đến ${editor.max}${editor.unit}`;
  return null;
}

export function draftProblem(name: string, steps: readonly SceneStep[]): string | null {
  const trimmed = name.trim();
  if (trimmed.length === 0) return "Nhập tên cảnh";
  if (trimmed.length > MAX_SCENE_NAME) return `Tên cảnh tối đa ${MAX_SCENE_NAME} ký tự`;
  if (steps.length === 0) return "Thêm ít nhất một bước";
  if (steps.length > MAX_SCENE_STEPS) return `Tối đa ${MAX_SCENE_STEPS} bước`;
  for (const [index, step] of steps.entries()) {
    const problem = valueProblem(step.capability, step.value);
    if (problem) return `Bước ${index + 1}: ${problem}`;
  }
  return null;
}

export function addStep(steps: readonly SceneStep[], step: SceneStep): SceneStep[] {
  return steps.length >= MAX_SCENE_STEPS ? [...steps] : [...steps, step];
}

export function removeStep(steps: readonly SceneStep[], index: number): SceneStep[] {
  return steps.filter((_, position) => position !== index);
}

export function moveStep(steps: readonly SceneStep[], index: number, direction: -1 | 1): SceneStep[] {
  const target = index + direction;
  if (index < 0 || index >= steps.length || target < 0 || target >= steps.length) return [...steps];
  const moving = steps[index];
  const other = steps[target];
  if (!moving || !other) return [...steps];
  return steps.map((step, position) => {
    if (position === index) return other;
    if (position === target) return moving;
    return step;
  });
}

export function replaceStep(steps: readonly SceneStep[], index: number, step: SceneStep): SceneStep[] {
  return steps.map((current, position) => (position === index ? step : current));
}

export function stepsOf(scene: Scene): SceneStep[] {
  return scene.steps.map((step) => ({ device_id: step.device_id, capability: step.capability, value: step.value }));
}

export const RUN_STATUS_LABEL: Record<SceneRunStatus, string> = {
  running: "Đang chạy",
  succeeded: "Hoàn tất",
  stopped: "Dừng",
  interrupted: "Bị gián đoạn",
};

export const STEP_STATUS_LABEL: Record<SceneStepStatus, string> = {
  pending: "Chờ",
  succeeded: "Đã xác minh",
  awaiting_confirmation: "Chờ xác nhận",
  stopped: "Không xác minh",
  not_run: "Không chạy",
};

const REASON_TEXT: Record<string, string> = {
  NOT_VERIFIED: "Thiết bị không báo trạng thái mới trong thời gian chờ",
  NOT_VERIFIED_IN_TIME: "Chưa xác minh kịp; lệnh có thể vẫn hoàn tất sau",
  // L-05: confirmation happens in Phê duyệt (owner). Lịch sử is a read-only record and has no confirm action.
  CONFIRMATION_REQUIRED: "Thao tác này cần chủ nhà phê duyệt trong mục Phê duyệt",
  DEVICE_NOT_FOUND: "Thiết bị không còn trong nhà",
  GATEWAY_ERROR: "Thiết bị từ chối lệnh",
  DEVICE_OFFLINE: "Thiết bị đang ngoại tuyến",
  DEVICE_BUSY: "Thiết bị đang bận với lệnh khác",
  FORBIDDEN_ROLE: "Tài khoản không có quyền với thiết bị này",
};

export function stepReasonText(reason: string | null): string | null {
  if (reason === null) return null;
  return REASON_TEXT[reason] ?? reason;
}

/** One line for a run: how many steps were verified, and where it stopped. */
export function runSummary(run: SceneRun): string {
  if (run.status === "running") return `Đang chạy: ${run.verified}/${run.total} bước đã xác minh`;
  if (run.status === "succeeded") return `Đã xác minh ${run.verified}/${run.total} bước`;
  const stopped = run.steps.find((step) => step.status === "stopped" || step.status === "awaiting_confirmation");
  const where = stopped ? `dừng ở bước ${stopped.position}` : "dừng";
  return `Đã xác minh ${run.verified}/${run.total} bước, ${where}`;
}

export function isRunFinished(run: SceneRun): boolean {
  return run.status !== "running";
}
