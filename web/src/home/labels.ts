// Vietnamese labels for backend enums. Wording follows VISUAL_DESIGN_STANDARD.md §3.3.
// Never write "thất bại" for a command whose outcome is unknown: use "Chưa xác minh".

import type { CapabilityKind, CommandStatus, DisplayStatus } from "../api/types";

export const DISPLAY_STATUS_LABEL: Record<DisplayStatus, string> = {
  confirmed: "Đã xác nhận",
  simulated: "Giả lập",
  pending: "Đang chờ",
  stale: "Cũ",
  unknown: "Chưa rõ",
  offline: "Mất kết nối",
};

// "dispatched" means the command was sent and the device has not answered yet: it is still in
// progress, not waiting for a person. Only "awaiting_confirmation" waits for a human approval.
export const COMMAND_STATUS_LABEL: Record<CommandStatus, string> = {
  requested: "Đã nhận",
  awaiting_confirmation: "Chờ phê duyệt",
  rejected: "Không được phép",
  dispatching: "Đang thực hiện…",
  dispatched: "Đang thực hiện…",
  succeeded: "Thành công",
  timed_out: "Chưa xác minh",
  failed: "Không gửi được",
  cancelled: "Đã hủy",
  expired: "Hết hạn",
  interrupted: "Chưa xác minh",
};

/** Command statuses in which the device has not answered yet. */
export const IN_PROGRESS_COMMAND_STATUSES: ReadonlySet<CommandStatus> = new Set<CommandStatus>([
  "requested",
  "dispatching",
  "dispatched",
]);

export const TERMINAL_COMMAND_STATUSES: ReadonlySet<CommandStatus> = new Set<CommandStatus>([
  "succeeded",
  "rejected",
  "failed",
  "cancelled",
  "expired",
  "timed_out",
  "interrupted",
]);

export const CAPABILITY_LABEL: Record<CapabilityKind, string> = {
  on_off: "Bật / tắt",
  brightness: "Độ sáng",
  position: "Mức mở",
  target_temperature: "Nhiệt độ đặt",
  hvac_mode: "Chế độ",
  lock: "Khóa",
  temperature: "Nhiệt độ",
  humidity: "Độ ẩm",
  occupancy: "Có người",
  power: "Công suất",
};

export const VERIFICATION_LABEL: Record<"correlated" | "state_match", string> = {
  correlated: "Thiết bị báo cáo đúng lệnh này",
  state_match: "Trạng thái thiết bị khớp với lệnh",
};

/** Risk shown next to a confirmation request: the device capability's safety class. */
export const SAFETY_LABEL: Record<"normal" | "high_power" | "security", string> = {
  normal: "Thông thường",
  high_power: "Công suất lớn: nguy cơ khi để chạy không có người trông",
  security: "An ninh: ảnh hưởng tới khóa cửa và an toàn ra vào",
};

export const ROLE_LABEL: Record<"owner" | "member" | "guest", string> = {
  owner: "Chủ nhà",
  member: "Thành viên",
  guest: "Khách",
};

export function formatValue(
  kind: CapabilityKind,
  value: boolean | number | string | null,
): string {
  if (value === null) return "Chưa có số liệu";
  if (kind === "on_off") return value === true ? "Bật" : value === false ? "Tắt" : String(value);
  if (kind === "occupancy") return value === true ? "Có người" : "Không có người";
  if (kind === "lock") return value === "locked" ? "Đã khóa" : value === "unlocked" ? "Đang mở khóa" : String(value);
  if (kind === "brightness" || kind === "position" || kind === "humidity") return `${value}%`;
  if (kind === "target_temperature" || kind === "temperature") return `${value}°C`;
  if (kind === "power") return `${value} W`;
  return String(value);
}

const REASON_LABEL: Record<string, string> = {
  CONFIRMATION_REQUIRED: "Cần chủ nhà xác nhận trước khi gửi.",
  FORBIDDEN_ROLE: "Vai trò của bạn không đủ quyền cho thao tác này.",
  AUTOMATION_NOT_ALLOWED: "Thao tác này không cho phép tự động hóa.",
  DEVICE_OFFLINE: "Thiết bị đang mất kết nối.",
  DEVICE_BUSY: "Thiết bị đang xử lý một lệnh khác.",
  WRONG_HOME: "Thiết bị không thuộc nhà này.",
};

/** Human text for a policy reason. Unknown codes are shown as the code, never invented wording. */
export function reasonText(code: string, message?: string): string {
  return message ?? REASON_LABEL[code] ?? code;
}
