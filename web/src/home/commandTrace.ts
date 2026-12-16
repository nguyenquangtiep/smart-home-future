// Display only the provenance the history endpoint has corroborated.
import type { CommandRecord, CommandSource, CommandStatus, HistoryCommandRecord, Role } from "../api/types";
import { IN_PROGRESS_COMMAND_STATUSES, ROLE_LABEL, reasonText } from "./labels";

/** Fixed synthetic demo accounts seeded by the backend (src/smarthome/auth/demo_login.py, DEMO_USER_IDS). */
const DEMO_ACCOUNT_ROLE = new Map<string, Role>([
  ["user-owner", "owner"],
  ["user-member", "member"],
  ["user-guest", "guest"],
]);

export const COMMAND_SOURCE_LABEL: Record<CommandSource, string> = {
  manual: "Thủ công",
  assistant_plan: "Trợ lý · kế hoạch",
  scene: "Cảnh",
  agent: "Trợ lý AI",
  automation: "Tự động hóa",
  unknown: "Không rõ nguồn",
};

/** One sentence per source, for the cell's accessible description. */
export const COMMAND_SOURCE_HINT: Record<CommandSource, string> = {
  manual: "Lệnh gửi trực tiếp, không qua kế hoạch Trợ lý hay lần chạy Cảnh.",
  assistant_plan: "Bước lệnh có liên kết với kế hoạch Trợ lý đã chạy; không khẳng định có gọi mô hình AI.",
  scene: "Một bước khi người gửi chạy một cảnh.",
  agent: "Do tác tử AI gửi thay người dùng.",
  automation: "Do quy tắc hoặc lịch tự động gửi, không có người bấm.",
  unknown: "Bản ghi không đủ dữ liệu để biết nguồn lệnh.",
};

type TraceFields = Pick<CommandRecord, "status" | "reasons" | "actor_id" | "confirmed_by">;

export function commandSource(record: Pick<HistoryCommandRecord, "source">): CommandSource {
  switch (record.source) {
    case "manual":
    case "assistant_plan":
    case "scene":
    case "agent":
    case "automation":
      return record.source;
    default:
      return "unknown";
  }
}

export type PersonKind = "self" | "demo" | "masked" | "unknown";

export interface PersonLabel {
  kind: PersonKind;
  text: string;
}

/**
 * Label of a person ID that the history response already returns to this viewer. A synthetic demo account gets its
 * seeded role label (it is shared by demo visitors, so it is never called "Bạn"). The viewer's own ID is "Bạn".
 * Any other ID becomes a stable short code derived from the ID, never the ID itself, a name or a guessed role.
 */
export function personLabel(id: string | null | undefined, viewerId: string | null, demoHome = false): PersonLabel {
  if (id === undefined || id === null || id === "") return { kind: "unknown", text: "Không rõ" };
  const demoRole = demoHome ? DEMO_ACCOUNT_ROLE.get(id) : undefined;
  if (demoRole !== undefined) return { kind: "demo", text: `${ROLE_LABEL[demoRole]} (demo)` };
  if (viewerId !== null && id === viewerId) return { kind: "self", text: "Bạn" };
  return { kind: "masked", text: `Người dùng #${maskedCode(id)}` };
}

/** Four-character code from a 32-bit FNV-1a hash: the same ID always gives the same code, the ID is not shown. */
export function maskedCode(id: string): string {
  let hash = 0x811c9dc5;
  for (let index = 0; index < id.length; index += 1) {
    hash ^= id.charCodeAt(index);
    hash = Math.imul(hash, 0x01000193) >>> 0;
  }
  return hash.toString(36).toUpperCase().padStart(4, "0").slice(-4);
}

export type ApprovalTrace =
  | { kind: "pending" }
  | { kind: "decision_processing" }
  | { kind: "approved"; by: string; self: boolean }
  | { kind: "refused"; by: string }
  | { kind: "decision_interrupted"; by: string }
  | { kind: "approval_not_accepted"; by: string }
  | { kind: "expired" }
  | { kind: "missing_evidence" }
  | { kind: "unknown" }
  | { kind: "none" };

const has = (record: TraceFields, code: string) => record.reasons.some((reason) => reason.code === code);

/**
 * What the record proves about the approval step. ``confirmed_by`` is the person who decided; the reason codes the
 * engine writes on the decided paths tell a refusal, an interrupted decision and an approval the server did not
 * accept apart from an approval.
 */
export function approvalTrace(record: TraceFields): ApprovalTrace {
  if (record.status === "awaiting_confirmation") return { kind: "pending" };
  if (record.confirmed_by === undefined) return { kind: "unknown" };
  const decider = record.confirmed_by;
  if (decider !== null && decider !== "") {
    if (record.status === "requested") return { kind: "decision_processing" };
    if (has(record, "REJECTED_BY_OWNER")) return { kind: "refused", by: decider };
    if (has(record, "CONFIRMATION_INTERRUPTED")) return { kind: "decision_interrupted", by: decider };
    if (has(record, "APPROVER_NOT_AUTHORIZED") || has(record, "AUTHORIZATION_UNAVAILABLE")) {
      return { kind: "approval_not_accepted", by: decider };
    }
    return { kind: "approved", by: decider, self: decider === record.actor_id };
  }
  if (record.status === "expired") return { kind: "expired" };
  if (has(record, "CONFIRMATION_REQUIRED")) return { kind: "missing_evidence" };
  return { kind: "none" };
}

/** One line for the approval part of the trace. Names come from ``personLabel`` only. */
export function approvalText(trace: ApprovalTrace, viewerId: string | null, demoHome = false): string {
  switch (trace.kind) {
    case "pending":
      return "Đang chờ chủ nhà duyệt";
    case "decision_processing":
      return "Đang xử lý quyết định duyệt";
    case "approved":
      return `Đã duyệt: ${personLabel(trace.by, viewerId, demoHome).text}${trace.self ? " (tự duyệt)" : ""}`;
    case "refused":
      return `Từ chối: ${personLabel(trace.by, viewerId, demoHome).text}`;
    case "decision_interrupted":
      return `Quyết định bị gián đoạn: ${personLabel(trace.by, viewerId, demoHome).text}`;
    case "approval_not_accepted":
      return `Duyệt không được chấp nhận: ${personLabel(trace.by, viewerId, demoHome).text}`;
    case "expired":
      return "Không ai duyệt trước khi hết hạn";
    case "missing_evidence":
      return "Không có bản ghi người duyệt";
    case "unknown":
      return "Chưa rõ thông tin duyệt";
    case "none":
      return "Không có bước duyệt";
  }
}

/**
 * Notes of a history row. CONFIRMATION_REQUIRED is shown only while the command is still waiting; afterwards the
 * approval trace states what happened, so a finished command never reads as still needing the owner. Every other
 * reason (refusal, expiry, timeout, failure) keeps its own wording. The persisted reasons are not changed.
 */
export function historyNotes(record: Pick<CommandRecord, "status" | "reasons">): string[] {
  return record.reasons
    .filter((reason) => reason.code !== "CONFIRMATION_REQUIRED" || record.status === "awaiting_confirmation")
    .map((reason) => reasonText(reason.code, reason.message));
}

export type HistoryAction = "open_approvals" | "wait_for_owner" | "in_progress" | "none";

/** What the Thao tác cell offers. Only an owner can open the approval centre for a waiting command. */
export function historyAction(status: CommandStatus, role: Role): HistoryAction {
  if (status === "awaiting_confirmation") return role === "owner" ? "open_approvals" : "wait_for_owner";
  if (IN_PROGRESS_COMMAND_STATUSES.has(status)) return "in_progress";
  return "none";
}
