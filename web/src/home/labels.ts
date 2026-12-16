// Vietnamese labels for backend enums. Wording follows VISUAL_DESIGN_STANDARD.md §3.3.
// Never write "thất bại" for a command whose outcome is unknown: use "Chưa xác minh".

import type { CapabilityKind, CommandStatus, DisplayStatus } from "../api/types";

export const DISPLAY_STATUS_LABEL: Record<DisplayStatus, string> = {
  confirmed: "Đã xác nhận",
  simulated: "Giả lập",
  pending: "Đang chờ",
  stale: "Số liệu cũ",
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

/**
 * Extra line for a history row whose command never reached the device. A refused command stays in the history as a
 * record (M-06), so the row says it was not sent; other rows add nothing.
 */
export function commandSentNote(status: CommandStatus): string | null {
  return status === "rejected" ? "chưa gửi tới thiết bị" : null;
}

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
  if (kind === "lock") return value === "locked" ? "Đã khóa" : value === "unlocked" ? "Đã mở khóa" : String(value);
  if (kind === "brightness" || kind === "position" || kind === "humidity") return `${value}%`;
  if (kind === "target_temperature" || kind === "temperature") return `${value}°C`;
  if (kind === "power") return `${value} W`;
  return String(value);
}

/**
 * The value a pending command is moving to. A lock that is still moving is "Đang khóa" or "Đang mở khóa"; other
 * capabilities show their value as usual.
 */
export function formatPendingValue(kind: CapabilityKind, value: boolean | number | string | null): string {
  if (kind === "lock" && value === "unlocked") return "Đang mở khóa";
  if (kind === "lock" && value === "locked") return "Đang khóa";
  return formatValue(kind, value);
}

/**
 * Text for a command the person asked for. A lock command names its action ("Khóa", "Mở khóa"), not a state, so it
 * never reads as "Khóa → Đang mở khóa". Other capabilities pair the capability label with the requested value.
 */
export function commandText(
  kind: CapabilityKind,
  value: boolean | number | string | null,
  separator: string = " → ",
): string {
  if (kind === "lock" && value === "unlocked") return "Mở khóa";
  if (kind === "lock" && value === "locked") return "Khóa";
  return `${CAPABILITY_LABEL[kind]}${separator}${formatValue(kind, value)}`;
}

/**
 * A lock device's name used inside a sentence that already says "mở khóa": "Khóa cửa chính" becomes "cửa chính", so
 * the sentence reads "mở khóa cửa chính" and not "mở khóa Khóa cửa chính".
 */
export function lockTargetPhrase(deviceName: string): string {
  return deviceName.replace(/^Khóa\s+/i, "");
}

const REASON_LABEL: Record<string, string> = {
  CONFIRMATION_REQUIRED: "Cần chủ nhà xác nhận trước khi gửi.",
  FORBIDDEN_ROLE: "Vai trò của bạn không đủ quyền cho thao tác này.",
  AUTOMATION_NOT_ALLOWED: "Thao tác này không cho phép tự động hóa.",
  DEVICE_OFFLINE: "Thiết bị đang mất kết nối.",
  DEVICE_BUSY: "Thiết bị đang xử lý một lệnh khác.",
  WRONG_HOME: "Thiết bị không thuộc nhà này.",
};

/** Safety class words the backend may place inside a reason message, mapped to Vietnamese. */
const SAFETY_WORD_VI: Record<string, string> = {
  security: "an ninh",
  high_power: "công suất lớn",
  normal: "thông thường",
};

/**
 * A backend message may quote an English safety class ("(security)"). Shown as is, it would leave English inside
 * Vietnamese copy, so the class word is replaced with its Vietnamese label. Other wording is kept unchanged.
 */
export function localizeReasonMessage(message: string): string {
  return message.replace(/\b(security|high_power|normal)\b/g, (word) => SAFETY_WORD_VI[word] ?? word);
}

/** Human text for a policy reason. Unknown codes are shown as the code, never invented wording. */
export function reasonText(code: string, message?: string): string {
  return message !== undefined ? localizeReasonMessage(message) : (REASON_LABEL[code] ?? code);
}
