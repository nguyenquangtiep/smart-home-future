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
import { IN_PROGRESS_COMMAND_STATUSES } from "./labels";

export const MAX_SUGGESTIONS = 6;

export type Tone = "success" | "warning" | "danger" | "info" | "neutral";

export const PLAN_CHECK_LABEL: Record<PlanCheckStatus, string> = {
  ready: "Sẵn sàng để thực hiện",
  needs_confirmation: "Cần chủ nhà xác nhận",
  rejected: "Không thể thực hiện",
  authorization_denied: "Không được phép theo vai trò hoặc nhà",
  policy_denied: "Bị chính sách an toàn chặn",
  clarify: "Cần làm rõ yêu cầu",
  unsupported: "Ngoài khả năng của hệ thống",
  llm_unavailable: "Trợ lý AI chưa sẵn sàng",
  invalid_output: "Không đọc được kế hoạch",
  advisory: "Gợi ý cho sau, chưa thực hiện",
  answered: "Trạng thái hiện tại",
  cancelled: "Đã hủy yêu cầu",
};

/** "19:00 hôm nay", "06:00 ngày mai", "sau 30 phút": when an advisory reply is meant for. */
export function temporalLabel(temporal: PlanResult["temporal"]): string | null {
  if (!temporal || temporal.kind !== "future") return null;
  if (temporal.in_minutes !== null) return `sau ${temporal.in_minutes} phút`;
  if (temporal.at === null) return "lúc khác";
  return `${temporal.at} ${temporal.day === "tomorrow" ? "ngày mai" : "hôm nay"}`;
}

const FAILURE_HEADLINE: Record<
  "quota_exceeded" | "quota_unavailable" | "too_large" | "rate_limited" | "error",
  [string, Tone]
> = {
  quota_exceeded: ["Đã hết lượt AI", "warning"],
  rate_limited: ["Gửi quá nhanh", "warning"],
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
  result: Pick<PlanResult, "status" | "provider" | "can_run" | "cancelled">,
  failure: { kind: keyof typeof FAILURE_HEADLINE } | null,
  role: Role = "member",
): [string, Tone] {
  if (failure !== null) return FAILURE_HEADLINE[failure.kind];
  if (result.cancelled) return ["Đã hủy yêu cầu", "neutral"];
  if (result.status === "llm_unavailable") {
    return result.provider === null ? ["AI chưa bật", "neutral"] : ["Lỗi nhà cung cấp AI", "danger"];
  }
  if (result.status === "invalid_output") return [PLAN_CHECK_LABEL.invalid_output, "danger"];
  if (result.status === "advisory" || result.status === "answered") return [PLAN_CHECK_LABEL[result.status], "info"];
  return [planCheckLabel(result.status, role), result.can_run ? "info" : "neutral"];
}

/** Only the day of AI quota is named here: the server's provider day, not the calendar day in Vietnam. */
/** Shape the UI reads. Older servers send only the legacy fields; they are mapped here once. */
export interface QuotaView {
  enabled: boolean;
  personalUsed: number;
  /** Own daily cap; null for a private account (no personal cap). */
  personalLimit: number | null;
  personalRemaining: number | null;
  /** Effective daily headroom: what can still start in this provider day. */
  availableToday: number;
  /** Effective rolling 60-second headroom: temporary pressure only. */
  availableRollingMinute: number;
  rollingMinuteLimit: number;
  inFlight: boolean;
  resetsAt: string;
  timezone: string;
  pool: AssistantQuota["pool"];
}

/** The primary fields when the server sends them; otherwise the same meaning from the legacy ones. */
export function quotaView(quota: AssistantQuota): QuotaView {
  const personal = quota.personal;
  const available = quota.available_now;
  const legacyPersonalRemaining = quota.personal_remaining;
  return {
    enabled: quota.enabled,
    personalUsed: personal?.used ?? quota.today.used,
    personalLimit: personal ? personal.limit : legacyPersonalRemaining === null ? null : quota.today.limit,
    personalRemaining: personal ? personal.remaining : legacyPersonalRemaining,
    availableToday: available?.today ?? (quota.enabled ? quota.today.remaining : 0),
    availableRollingMinute: available?.rolling_minute ?? (quota.enabled ? quota.minute.remaining : 0),
    rollingMinuteLimit: quota.rolling_minute_limit ?? quota.minute.limit,
    inFlight: available?.in_flight ?? quota.in_flight,
    resetsAt: quota.resets_at,
    timezone: quota.timezone,
    pool: quota.pool,
  };
}

const VN_ZONE = "Asia/Ho_Chi_Minh"; // the display zone (code only; never shown to the person)
const VN_DAY = new Intl.DateTimeFormat("en-CA", { timeZone: VN_ZONE, year: "numeric", month: "2-digit", day: "2-digit" });
const VN_CLOCK = new Intl.DateTimeFormat("en-GB", { timeZone: VN_ZONE, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

/**
 * The reset instant in Vietnam time, short: "15:00 giờ VN". The date is added only when that
 * instant falls on another Vietnam calendar day than now ("15:00 ngày 11/12 giờ VN").
 */
export function resetLabelVN(resetsAt: string, nowMs: number): string {
  const at = new Date(resetsAt);
  const clock = VN_CLOCK.format(at);
  const day = VN_DAY.format(at);
  if (day === VN_DAY.format(new Date(nowMs))) return `${clock} giờ VN`;
  const [, month, dayOfMonth] = day.split("-");
  return `${clock} ngày ${dayOfMonth}/${month} giờ VN`;
}

/**
 * The short line for the Assistant panel and the governance card. Personal usage and effective
 * availability keep separate labels, so a shared limit is never read as the person's own use.
 * Example: "Lượt riêng: 10/10 · Hiện dùng được: 7 · Đặt lại: 15:00 giờ VN".
 */
export function quotaSummaryLine(quota: AssistantQuota, nowMs: number = Date.now()): string {
  const view = quotaView(quota);
  const reset = resetLabelVN(view.resetsAt, nowMs);
  const personal =
    view.personalLimit === null
      ? `Lượt riêng: đã dùng ${view.personalUsed} (không có hạn mức riêng)`
      : `Lượt riêng: ${view.personalRemaining ?? 0}/${view.personalLimit}`;
  return `${personal} · Hiện dùng được: ${view.availableToday} · Đặt lại: ${reset}`;
}

/** Temporary notes, shown as text (never hover-only). Null when nothing is waiting. */
export function quotaWaitNote(quota: AssistantQuota): string | null {
  const view = quotaView(quota);
  if (view.inFlight) return "Một lượt của bạn đang chạy. Lượt tiếp theo sẽ bị từ chối cho tới khi lượt này xong.";
  if (view.availableRollingMinute === 0) {
    return `Đã dùng hết ${view.rollingMinuteLimit} lượt trong 60 giây gần nhất. Thử lại sau ít phút.`;
  }
  return null;
}

/** The expandable detail: what each number means. Plain text in a native details element. */
export function quotaDetailLines(quota: AssistantQuota, nowMs: number = Date.now()): string[] {
  const view = quotaView(quota);
  const lines = [
    view.personalLimit === null
      ? "Lượt riêng: số lượt bạn đã thử trong ngày AI này. Tài khoản riêng không có hạn mức riêng; quỹ chung là giới hạn duy nhất."
      : "Lượt riêng: số lượt bạn đã thử trong ngày AI này và phần còn lại của riêng bạn. Lượt thử lỗi vẫn được tính.",
    "Hiện dùng được: số lượt còn có thể bắt đầu trong ngày AI này, sau khi trừ quỹ dùng chung. Có thể giảm dù lượt riêng còn, khi quỹ chung đã gần hết.",
    `Giới hạn 60 giây: tối đa ${view.rollingMinuteLimit} lượt trong 60 giây gần nhất. Đây là giới hạn tạm thời, không phải hết lượt trong ngày.`,
    `Ngày AI đặt lại lúc ${resetLabelVN(view.resetsAt, nowMs)}. Sau mốc đó hạn mức được tính lại, nhưng quỹ dùng chung có thể vẫn đã hết.`,
  ];
  return lines;
}

/** One line for the Assistant panel, or null when nothing is known. */
export function quotaLine(quota: AssistantQuota | null, nowMs: number = Date.now()): string | null {
  if (quota === null) return null;
  if (!quota.enabled) return "AI nâng cao chưa bật. Lệnh điều khiển đơn giản vẫn hoạt động.";
  return quotaSummaryLine(quota, nowMs);
}

/** Wait this long after the reset instant before reloading: absorbs small clock differences. */
const RESET_MARGIN_MS = 2_000;
/** Never reload more often than this from the reset timer, even when the clocks disagree. */
const RESET_MIN_DELAY_MS = 5_000;
/** A return to the visible tab reloads the allowance only when the last load is at least this old. */
export const VISIBLE_RELOAD_MIN_GAP_MS = 30_000;

/** Delay until one reload after the server's reset instant (never a polling loop). */
export function quotaRefreshDelayMs(resetsAt: string, nowMs: number): number {
  const untilReset = Date.parse(resetsAt) - nowMs;
  return Math.max(untilReset + RESET_MARGIN_MS, RESET_MIN_DELAY_MS);
}

/** Whether returning to the visible tab should reload the allowance now. */
export function shouldReloadOnVisible(lastLoadMs: number, nowMs: number): boolean {
  return nowMs - lastLoadMs >= VISIBLE_RELOAD_MIN_GAP_MS;
}

/**
 * Keeps only the newest of several overlapping requests. A slower, older answer must not overwrite a
 * newer one: each caller takes a ticket before it asks, and applies the answer only if it is still
 * the latest ticket.
 */
export function latestRequestGate(): { issue: () => number; isLatest: (ticket: number) => boolean } {
  let issued = 0;
  return {
    issue: () => {
      issued += 1;
      return issued;
    },
    isLatest: (ticket) => ticket === issued,
  };
}

export const STEP_OUTCOME_LABEL: Record<StepOutcome, string> = {
  allow: "Được phép",
  require_confirmation: "Cần chủ nhà xác nhận",
  deny: "Không được phép",
};

export const PLAN_STATUS_LABEL: Record<StoredPlanStatus, string> = {
  pending_approval: "Chờ bạn xác nhận",
  awaiting_replacement: "Chờ bổ sung thông tin",
  approved: "Đã xác nhận, chưa thực hiện",
  executing: "Đang chạy",
  succeeded: "Đã chạy xong",
  stopped: "Đã dừng",
  blocked: "Không chạy",
  // The stored status does not say who stopped the plan, so the label stays neutral (L-04).
  rejected: "Đã dừng",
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
    case "already_satisfied":
      return "Đã đúng sẵn, không cần gửi lệnh";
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
  if (state === "already_satisfied") return "info";
  if (state === "awaiting_confirmation") return "warning";
  if (state === "stopped") return "danger";
  return "neutral";
}

/** A live command record as the server reports it (realtime or REST). */
export type LiveCommands = Record<string, { status: CommandStatus; verification: "correlated" | "state_match" | null }>;

/** What a plan step shows. The plan record is a snapshot taken when the run ended: a command that
 *  the device confirms later must not stay "Chưa xác minh" here. The live command record, which the
 *  server verifies, takes precedence. Nothing still in progress is ever shown as done. */
export function stepDisplay(
  result: PlanStepResult,
  live: { status: CommandStatus; verification: "correlated" | "state_match" | null } | undefined,
): { label: string; tone: Tone } {
  if (live !== undefined) {
    // Success needs the server's verification evidence. A bare status is never enough.
    if (live.status === "succeeded" && live.verification === null) return { label: "Chưa xác minh", tone: "warning" };
    const liveDisplay = LIVE_STEP_DISPLAY[live.status];
    if (liveDisplay !== undefined) return liveDisplay;
  }
  return { label: stepStateLabel(result), tone: stepTone(result.status) };
}

const LIVE_STEP_DISPLAY: Partial<Record<CommandStatus, { label: string; tone: Tone }>> = {
  succeeded: { label: "Đã xong, đã xác minh", tone: "success" },
  requested: { label: "Đang thực hiện…", tone: "info" },
  dispatching: { label: "Đang thực hiện…", tone: "info" },
  dispatched: { label: "Đang thực hiện…", tone: "info" },
  awaiting_confirmation: { label: "Chờ phê duyệt", tone: "warning" },
  failed: { label: "Không gửi được", tone: "danger" },
  rejected: { label: "Không được phép", tone: "danger" },
  cancelled: { label: "Đã hủy", tone: "neutral" },
  expired: { label: "Hết hạn", tone: "neutral" },
  timed_out: { label: "Chưa xác minh", tone: "danger" },
  interrupted: { label: "Chưa xác minh", tone: "danger" },
};

export interface PlanProgress {
  total: number;
  verified: number;
  inProgress: number;
  awaiting: number;
  unverified: number;
  failed: number;
  notRun: number;
  /** Steps already in the requested state: counted apart from verified, nothing was sent. */
  satisfied: number;
}

/** Counts each step from its live command record when there is one, else from the stored result. */
export function planProgress(stored: StoredPlan, live: LiveCommands): PlanProgress {
  const progress: PlanProgress = {
    total: stored.steps.length,
    verified: 0,
    inProgress: 0,
    awaiting: 0,
    unverified: 0,
    failed: 0,
    notRun: 0,
    satisfied: 0,
  };
  stored.steps.forEach((_, index) => {
    const result = stored.results[index];
    const liveCommand = result?.command_id != null ? live[result.command_id] : undefined;
    if (liveCommand !== undefined) {
      countLiveStep(progress, liveCommand);
    } else {
      countStoredStep(progress, result);
    }
  });
  return progress;
}

function countLiveStep(progress: PlanProgress, command: { status: CommandStatus; verification: "correlated" | "state_match" | null }): void {
  if (command.status === "succeeded") {
    if (command.verification !== null) progress.verified += 1;
    else progress.unverified += 1;
  } else if (IN_PROGRESS_COMMAND_STATUSES.has(command.status)) {
    progress.inProgress += 1;
  } else if (command.status === "awaiting_confirmation") {
    progress.awaiting += 1;
  } else if (command.status === "timed_out" || command.status === "interrupted") {
    progress.unverified += 1;
  } else {
    progress.failed += 1;
  }
}

function countStoredStep(progress: PlanProgress, result: PlanStepResult | undefined): void {
  if (result?.status === "succeeded") progress.verified += 1;
  else if (result?.status === "already_satisfied") progress.satisfied += 1;
  else if (result?.status === "awaiting_confirmation") progress.awaiting += 1;
  else if (result?.status === "stopped") progress.unverified += 1;
  else progress.notRun += 1;
}

/** Headline for a plan that has started running. Before a run, the stored status is the answer. */
const BEFORE_RUN: ReadonlySet<StoredPlanStatus> = new Set<StoredPlanStatus>([
  "pending_approval",
  "approved",
  "rejected",
  "expired",
  "blocked",
]);

/** True once steps may have been sent to devices. */
export function planStartedRun(status: StoredPlanStatus): boolean {
  return !BEFORE_RUN.has(status);
}

export function planHeadline(stored: StoredPlan, progress: PlanProgress): { label: string; tone: Tone } {
  if (!planStartedRun(stored.status)) return { label: PLAN_STATUS_LABEL[stored.status], tone: planOutcome(stored).tone };
  if (progress.inProgress > 0 || stored.status === "executing") return { label: "Đang thực hiện…", tone: "info" };
  if (progress.total > 0 && progress.satisfied === progress.total) return { label: "Đã ở đúng trạng thái yêu cầu", tone: "info" };
  if (progress.total > 0 && progress.verified + progress.satisfied === progress.total) return { label: "Đã chạy xong", tone: "success" };
  if (progress.verified > 0) return { label: "Đã chạy một phần", tone: "warning" };
  return { label: PLAN_STATUS_LABEL[stored.status], tone: planOutcome(stored).tone };
}

/** One sentence for the whole run, counted from the reconciled steps. */
export function planProgressText(progress: PlanProgress): string {
  const parts = [`${progress.verified}/${progress.total} bước đã xác minh`];
  if (progress.satisfied > 0) parts.push(`${progress.satisfied} bước đã đúng sẵn, không gửi lệnh`);
  if (progress.inProgress > 0) parts.push(`${progress.inProgress} bước đang thực hiện`);
  if (progress.awaiting > 0) parts.push(`${progress.awaiting} bước chờ phê duyệt`);
  if (progress.unverified > 0) parts.push(`${progress.unverified} bước chưa xác minh`);
  if (progress.failed > 0) parts.push(`${progress.failed} bước không gửi được`);
  if (progress.notRun > 0) parts.push(`${progress.notRun} bước chưa chạy`);
  return `${parts.join("; ")}.`;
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

/**
 * Whether the run needs a second, step-level confirmation: a device policy asked for it (lock,
 * door, ...). An inferred step only needs the one plan confirmation (ADR 0015, 19). A server that
 * does not send the field gets the conservative answer: the step needs its own confirmation.
 */
export function policyConfirmationRequired(
  steps: { needs_confirmation: boolean; policy_confirmation?: boolean }[],
): boolean {
  return steps.some((step) => step.policy_confirmation ?? step.needs_confirmation);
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
      return { tone: "info", text: "Chờ bạn xác nhận. Chưa chạy lệnh nào." };
    case "awaiting_replacement":
      return {
        tone: "info",
        text: "Đang chờ bạn bổ sung thông tin để sửa kế hoạch này. Kế hoạch này sẽ không được chạy.",
      };
    case "approved":
      return { tone: "info", text: "Đã xác nhận nhưng chưa thực hiện. Bấm “Thực hiện” để chạy." };
    case "executing":
      return { tone: "info", text: "Đang chạy từng bước…" };
    case "succeeded":
      return { tone: "success", text: `Đã chạy xong. ${verified}/${total} bước được xác minh.` };
    case "stopped": {
      const waiting = plan.results.some((result) => result.status === "awaiting_confirmation");
      if (waiting) {
        return {
          tone: "warning",
          text: `Dừng để chờ xác nhận thao tác nhạy cảm (xem mục Phê duyệt). ${verified}/${total} bước đã xác minh; các bước sau chưa chạy.`,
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
      // The stored record does not name the actor, so this text states only what is known (L-04).
      return { tone: "neutral", text: "Kế hoạch đã dừng. Chưa chạy lệnh nào." };
  }
}

export interface PlanView {
  status: StoredPlanStatus;
  expires_at: string;
  steps: { needs_confirmation: boolean }[];
}

/** Why the person cannot run a live plan themselves, or null when they can. */
export type RunBlock = "owner_required" | null;

export interface PlanActions {
  /** "Xác nhận và thực hiện" (pending) or "Thực hiện" (already approved). */
  run: boolean;
  /** The run needs the owner's explicit self-confirmation dialog first (sensitive steps). */
  selfConfirm: boolean;
  /** "Hủy kế hoạch": withdraw a plan still waiting for confirmation. */
  reject: boolean;
  block: RunBlock;
}

const NO_ACTIONS: PlanActions = { run: false, selfConfirm: false, reject: false, block: null };

/**
 * Actions a plan offers now (V5.0.3). Approval and execution are one action for the person; the
 * client still approves the exact digest first and runs only after the approval succeeded. The
 * server checks each request on its own: these rules only decide what to show.
 *
 * - an expired plan offers nothing (an old plan is never run implicitly);
 * - members cannot run plans with sensitive steps: the plan is not handed to the owner;
 * - an owner runs sensitive steps only after an explicit self-confirmation dialog. This holds for
 *   demo owners too: demo accounts show the same workflow as private ones (V5.0.4).
 */
export function planActions(
  plan: PlanView,
  ctx: { role: Role },
  nowMs: number,
): PlanActions {
  if (ctx.role === "guest" || isExpired(plan.expires_at, nowMs)) return NO_ACTIONS;
  // A held plan can only be withdrawn: it is never approved or run from its card (ADR 0016, 19).
  if (plan.status === "awaiting_replacement") return { ...NO_ACTIONS, reject: true };
  if (plan.status !== "pending_approval" && plan.status !== "approved") return NO_ACTIONS;
  const sensitive = needsOwnerApproval(plan.steps);
  const reject = plan.status === "pending_approval";
  if (sensitive && ctx.role !== "owner") return { ...NO_ACTIONS, reject, block: "owner_required" };
  return { run: true, selfConfirm: policyConfirmationRequired(plan.steps), reject, block: null };
}

/** Step outcome wording from the reader's point of view: an owner confirms it themselves. */
export function stepOutcomeLabel(outcome: StepOutcome, role: Role): string {
  if (outcome === "require_confirmation" && role === "owner") return "Cần bạn xác nhận";
  return STEP_OUTCOME_LABEL[outcome];
}

/** Plan check headline from the reader's point of view. */
export function planCheckLabel(status: PlanCheckStatus, role: Role): string {
  if (status === "needs_confirmation" && role === "owner") return "Cần bạn xác nhận thao tác nhạy cảm";
  return PLAN_CHECK_LABEL[status];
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

/** The facts an informational reply is about, as shown to the person: blanks and repeats removed. */
export function answerFacts(result: Pick<PlanResult, "details">): string[] {
  const seen = new Set<string>();
  const facts: string[] = [];
  for (const line of result.details ?? []) {
    const text = line.trim();
    if (text === "" || seen.has(text)) continue;
    seen.add(text);
    facts.push(text);
  }
  return facts;
}
