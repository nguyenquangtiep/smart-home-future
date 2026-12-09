// Pure rules for the AI assistant: wording, expiry, who may approve, and what a stored plan's
// outcome means. Kept free of React so the honest-status rules can be unit tested.
// Never write "thất bại" for a step whose result is unknown: use "Chưa xác minh".

import type {
  AssistantQuota,
  CommandStatus,
  DeviceView,
  PlanCheckStatus,
  PlanResult,
  PlanStepResult,
  PlanStepState,
  Role,
  StepOutcome,
  StoredPlan,
  StoredPlanStatus,
} from "../api/types";

export const MAX_SUGGESTIONS = 6;

export type Tone = "success" | "warning" | "danger" | "info" | "neutral";

export const PLAN_CHECK_LABEL: Record<PlanCheckStatus, string> = {
  ready: "Sẵn sàng để duyệt",
  needs_confirmation: "Cần chủ nhà xác nhận",
  rejected: "Không thể thực hiện",
  clarify: "Cần làm rõ yêu cầu",
  unsupported: "Ngoài khả năng của hệ thống",
  llm_unavailable: "Trợ lý AI chưa sẵn sàng",
  invalid_output: "Không đọc được kế hoạch",
};

const FAILURE_HEADLINE: Record<"quota_exceeded" | "quota_unavailable" | "too_large" | "error", [string, Tone]> = {
  quota_exceeded: ["Đã hết lượt AI", "warning"],
  quota_unavailable: ["Chưa kiểm tra được hạn mức AI", "warning"],
  too_large: ["Yêu cầu quá dài", "warning"],
  error: ["Không gửi được yêu cầu", "danger"],
};

/**
 * Headline of a reply that has no stored plan yet. A refused request (no PlanResult from the
 * server) shows why; an unavailable planner says whether AI is off or the provider failed. The
 * planner sets ``provider`` only when a provider was configured and called.
 */
export function replyHeadline(
  result: Pick<PlanResult, "status" | "provider" | "can_run">,
  failure: { kind: keyof typeof FAILURE_HEADLINE } | null,
): [string, Tone] {
  if (failure !== null) return FAILURE_HEADLINE[failure.kind];
  if (result.status === "llm_unavailable") {
    return result.provider === null ? ["AI chưa bật", "neutral"] : ["Lỗi nhà cung cấp AI", "danger"];
  }
  if (result.status === "invalid_output") return [PLAN_CHECK_LABEL.invalid_output, "danger"];
  return [PLAN_CHECK_LABEL[result.status], result.can_run ? "info" : "neutral"];
}

/** One line about the caller's AI allowance for the assistant, or null when nothing is known. */
export function quotaLine(quota: AssistantQuota | null): string | null {
  if (quota === null) return null;
  if (!quota.enabled) return "AI đang tắt: yêu cầu không được gửi tới nhà cung cấp.";
  const who = quota.pool === "demo" ? "lượt dùng thử" : "lượt AI";
  return `Còn ${quota.today.remaining}/${quota.today.limit} ${who} hôm nay · tối đa ${quota.minute.limit} lượt/phút`;
}

export const STEP_OUTCOME_LABEL: Record<StepOutcome, string> = {
  allow: "Được phép",
  require_confirmation: "Cần chủ nhà xác nhận",
  deny: "Không được phép",
};

export const PLAN_STATUS_LABEL: Record<StoredPlanStatus, string> = {
  pending_approval: "Chờ duyệt",
  approved: "Đã duyệt, chưa chạy",
  executing: "Đang chạy",
  succeeded: "Đã chạy xong",
  stopped: "Đã dừng",
  blocked: "Không chạy",
  rejected: "Đã từ chối",
  expired: "Đã hết hạn",
  interrupted: "Chưa xác minh",
};

const STEP_FAILURE_LABEL: Partial<Record<CommandStatus, string>> = {
  failed: "Không gửi được",
  rejected: "Không được phép",
  cancelled: "Đã hủy",
  expired: "Hết hạn",
};

/** Label for one step result. Only a verified step reads as done; unknown outcomes stay unknown. */
export function stepStateLabel(result: PlanStepResult): string {
  switch (result.status) {
    case "succeeded":
      return "Đã xong, đã xác minh";
    case "awaiting_confirmation":
      return "Chờ chủ nhà xác nhận";
    case "not_run":
    case "pending":
      return "Chưa chạy";
    case "stopped":
      return (result.reason && STEP_FAILURE_LABEL[result.reason as CommandStatus]) || "Chưa xác minh";
  }
}

export function stepTone(state: PlanStepState): Tone {
  if (state === "succeeded") return "success";
  if (state === "awaiting_confirmation") return "warning";
  if (state === "stopped") return "danger";
  return "neutral";
}

/** Whether a plan needs the owner: any step that the policy marked as sensitive. */
export function needsOwnerApproval(steps: { needs_confirmation: boolean }[]): boolean {
  return steps.some((step) => step.needs_confirmation);
}

/** Only the owner approves plans with sensitive steps. Members approve their own safe plans. */
export function canApprove(role: Role, steps: { needs_confirmation: boolean }[]): boolean {
  if (role === "guest") return false;
  return role === "owner" || !needsOwnerApproval(steps);
}

export function isExpired(expiresAt: string, nowMs: number): boolean {
  return Date.parse(expiresAt) <= nowMs;
}

export function formatExpiry(expiresAt: string): string {
  return new Date(expiresAt).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
}

/** Plain-language result of a stored plan. Says what was NOT run as clearly as what was. */
export function planOutcome(plan: StoredPlan): { tone: Tone; text: string } {
  const { verified, total } = plan;
  switch (plan.status) {
    case "pending_approval":
      return { tone: "info", text: "Chờ bạn duyệt. Chưa chạy lệnh nào." };
    case "approved":
      return { tone: "info", text: "Đã duyệt. Bấm “Chạy” để thực hiện." };
    case "executing":
      return { tone: "info", text: "Đang chạy từng bước…" };
    case "succeeded":
      return { tone: "success", text: `Đã chạy xong. ${verified}/${total} bước được xác minh.` };
    case "stopped": {
      const waiting = plan.results.some((result) => result.status === "awaiting_confirmation");
      if (waiting) {
        return {
          tone: "warning",
          text: `Dừng để chờ chủ nhà xác nhận. ${verified}/${total} bước đã xác minh; các bước sau chưa chạy.`,
        };
      }
      return {
        tone: "danger",
        text: `Dừng ở bước chưa xác minh. ${verified}/${total} bước đã xác minh; các bước sau chưa chạy.`,
      };
    }
    case "blocked":
      return {
        tone: "danger",
        text: `Không gửi lệnh nào vì kế hoạch không còn hợp lệ với trạng thái hiện tại${
          plan.blocked_reason ? ` (${plan.blocked_reason})` : ""
        }.`,
      };
    case "interrupted":
      return {
        tone: "warning",
        text: "Hệ thống khởi động lại khi đang chạy. Bước đang chạy chưa rõ kết quả; kiểm tra Lịch sử trước khi làm lại.",
      };
    case "expired":
      return { tone: "neutral", text: "Đã hết hạn trước khi chạy. Chưa chạy lệnh nào." };
    case "rejected":
      return { tone: "neutral", text: "Đã từ chối. Chưa chạy lệnh nào." };
  }
}

export interface PlanView {
  status: StoredPlanStatus;
  expires_at: string;
  steps: { needs_confirmation: boolean }[];
}

/** Action buttons the plan offers now. The server still checks each action on its own. */
export function availableActions(plan: PlanView, role: Role, nowMs: number): { approve: boolean; reject: boolean; execute: boolean } {
  const live = !isExpired(plan.expires_at, nowMs);
  return {
    approve: plan.status === "pending_approval" && live && canApprove(role, plan.steps),
    reject: plan.status === "pending_approval" && live,
    execute: plan.status === "approved" && live,
  };
}

/** A verb followed by a device name, without repeating the verb ("Khóa cửa chính", not "Khóa Khóa"). */
export function withVerb(verb: string, name: string): string {
  const startsWithVerb = name.toLowerCase().startsWith(verb.toLowerCase() + " ");
  return startsWithVerb ? name : `${verb} ${name}`;
}

/** Suggested requests from the devices the person can actually command, as plain Vietnamese. */
export function suggestCommands(devices: DeviceView[]): string[] {
  const suggestions: string[] = [];
  for (const device of devices) {
    if (device.connectivity === "offline") continue;
    const kinds = new Set(device.capabilities.map((capability) => capability.kind));
    if (kinds.has("target_temperature")) suggestions.push(`${withVerb("Đặt", device.name)} ở 26 độ`);
    else if (kinds.has("on_off")) suggestions.push(withVerb("Tắt", device.name));
    else if (kinds.has("lock")) suggestions.push(withVerb("Khóa", device.name));
    if (suggestions.length === MAX_SUGGESTIONS) break;
  }
  return suggestions;
}
