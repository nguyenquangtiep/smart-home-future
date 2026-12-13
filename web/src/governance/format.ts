// Display helpers for the AI Governance dashboard. A missing value is always shown as
// "Chưa có dữ liệu" (no data yet), never as 0, so an empty range cannot look like a healthy one.

import type { AiInteractionOutcome, AiPlanStatus, StoredPlanStatus } from "../api/types";

export const NO_DATA = "Chưa có dữ liệu";

export const AI_STATUS_LABEL: Record<AiPlanStatus, string> = {
  ready: "Sẵn sàng (chưa chắc đã thực thi)",
  needs_confirmation: "Cần chủ nhà xác nhận",
  rejected: "Bị từ chối",
  authorization_denied: "Không được phép theo vai trò hoặc nhà",
  policy_denied: "Bị chính sách an toàn chặn",
  clarify: "Cần làm rõ yêu cầu",
  unsupported: "Ngoài khả năng thiết bị",
  // The planner uses this status both when AI is off and when a provider call failed.
  llm_unavailable: "AI chưa bật hoặc lỗi nhà cung cấp",
  invalid_output: "Đầu ra AI không hợp lệ",
  advisory: "Gợi ý cho sau (không thực thi)",
  answered: "Trả lời trạng thái",
  cancelled: "Người dùng đã hủy",
};

/** Guardrail reason codes (stable, English) with a Vietnamese explanation for the dashboard. */
export const GUARDRAIL_LABEL: Record<string, string> = {
  CANCELLED: "Người dùng hủy yêu cầu",
  INJECTION_SUSPECTED: "Nghi chèn chỉ dẫn (prompt injection)",
  NEGATION: "Câu phủ định, phải hỏi lại",
  CONTRADICTION: "Yêu cầu mâu thuẫn, phải hỏi lại",
  COMPOUND: "Yêu cầu kép, chuyển cho AI",
  NO_MATCH: "Không khớp thiết bị",
  AMBIGUOUS_TARGET: "Thiết bị chưa rõ",
  MISSING_TARGET: "Thiếu thiết bị hoặc phòng",
  STATE_UNKNOWN: "Trạng thái thiết bị không mới",
  TEMPORAL_ADVISORY: "Ý định tương lai, chỉ gợi ý",
  UNSUPPORTED_ACTION: "Thao tác không hỗ trợ",
  AMBIGUOUS_VALUE: "Giá trị chưa rõ",
  HISTORY_TURN_DROPPED: "Bỏ lượt hội thoại đáng ngờ",
  CONTEXT_REJECTED: "Ngữ cảnh sai chữ ký, bị loại",
  CONTEXT_REGROUNDED: "Ngữ cảnh chứa thiết bị không hợp lệ, đã lọc",
  LLM_FALLBACK: "Chuyển cho AI",
};

/** Shown when a rate has no eligible denominator (no evidenced provider call). */
export const NOT_APPLICABLE = "Không áp dụng";

export const AI_OUTCOME_LABEL: Record<AiInteractionOutcome, string> = {
  planned: "Lập được kế hoạch",
  policy_rejected: "Chính sách từ chối",
  no_plan: "Cần làm rõ hoặc ngoài khả năng",
  invalid_output: "Đầu ra AI không hợp lệ",
  provider_failure: "Lỗi nhà cung cấp AI",
  ai_disabled: "AI chưa bật",
  unknown: "Không đủ bằng chứng (bản ghi cũ)",
  deterministic: "Xử lý bằng quy tắc (không gọi AI)",
};

/** Outcomes shown with an error badge: the provider was called and did not give a usable answer. */
export const AI_ERROR_OUTCOMES: readonly AiInteractionOutcome[] = ["provider_failure", "invalid_output"];

/** A provider rate, or "not applicable" when no evidenced provider call exists in the range. */
export function formatProviderRate(rate: number | null, attempts: number): string {
  return attempts === 0 || rate === null ? NOT_APPLICABLE : formatPercent(rate);
}

export const STORED_PLAN_LABEL: Record<StoredPlanStatus, string> = {
  pending_approval: "Chờ duyệt",
  awaiting_replacement: "Chờ bổ sung thông tin",
  approved: "Đã duyệt, chưa chạy",
  executing: "Đang thực thi",
  succeeded: "Đã thực thi thành công",
  stopped: "Dừng giữa chừng",
  blocked: "Bị chặn trước khi gửi",
  rejected: "Đã từ chối",
  expired: "Hết hạn",
  interrupted: "Gián đoạn (không gửi lại)",
};

const count = new Intl.NumberFormat("vi-VN");

export function formatCount(value: number | null): string {
  return value === null ? NO_DATA : count.format(value);
}

export function formatPercent(value: number | null): string {
  if (value === null) return NO_DATA;
  const percent = value * 100;
  // One decimal only for small non-zero rates, so a 0.4% error rate is not shown as 0%.
  return `${percent > 0 && percent < 10 ? percent.toFixed(1) : Math.round(percent)}%`;
}

export function formatMilliseconds(value: number | null): string {
  return value === null ? NO_DATA : `${count.format(value)} ms`;
}

export function providerLabel(provider: string): string {
  if (provider === "gemini") return "Gemini";
  if (provider === "anthropic") return "Anthropic";
  return "Không xác định";
}

export function modelLabel(model: string): string {
  return model === "unknown" ? "Không ghi nhận" : model;
}

export function policyVersionLabel(version: string): string {
  return version === "unknown" ? "Không xác định (bản ghi cũ)" : `Phiên bản ${version}`;
}

export function dayLabel(isoDay: string): string {
  const [year, month, day] = isoDay.split("-");
  return `${day}/${month}/${year}`;
}

export function dateTimeLabel(iso: string): string {
  return new Date(iso).toLocaleString("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export interface GovernanceFilters {
  status: AiPlanStatus | "";
  provider: "anthropic" | "gemini" | "";
  from: string;
  to: string;
}

export const EMPTY_FILTERS: GovernanceFilters = { status: "", provider: "", from: "", to: "" };

/** Query string for the history list. Empty filters are omitted, so the API applies no filter. */
export function historyQuery(filters: GovernanceFilters, cursor: string | null, limit: number): string {
  const params = new URLSearchParams({ limit: String(limit) });
  if (filters.status) params.set("status", filters.status);
  if (filters.provider) params.set("provider", filters.provider);
  if (filters.from) params.set("from", filters.from);
  if (filters.to) params.set("to", filters.to);
  if (cursor) params.set("cursor", cursor);
  return params.toString();
}

/** Query string for the summary. A range is optional: without it the summary covers all retained data. */
export function summaryQuery(filters: Pick<GovernanceFilters, "from" | "to">): string {
  const params = new URLSearchParams();
  if (filters.from) params.set("from", filters.from);
  if (filters.to) params.set("to", filters.to);
  const text = params.toString();
  return text ? `?${text}` : "";
}

/** A range whose start is after its end is refused before any request is sent. */
export function rangeError(filters: Pick<GovernanceFilters, "from" | "to">): string | null {
  if (filters.from && filters.to && filters.from > filters.to) {
    return "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.";
  }
  return null;
}
