// Bounded conversation context for the assistant (V5.0.3). Pure functions, unit tested.
//
// The browser keeps the conversation; the server stores none of it. Each planning request carries
// the most recent earlier turns, within the same bounds the server enforces, so a reply such as
// "Phòng khách nha" can be understood. The turns are context for the model, never authorization:
// the server re-checks every step against the current home state.

import type { ConversationTurn, PlanResult, StoredPlan } from "../api/types";
import { PLAN_STATUS_LABEL } from "./assistantPlan";
import { CAPABILITY_LABEL, formatValue } from "./labels";

// Mirrors src/smarthome/agent/conversation.py. The server refuses anything larger (422).
export const MAX_TURNS = 10;
export const MAX_TURN_CHARS = 600;
export const MAX_HISTORY_CHARS = 4000;

export interface ConversationUserEntry {
  kind: "user";
  text: string;
}

export interface ConversationReplyEntry {
  kind: "reply";
  result: PlanResult;
  stored: StoredPlan | null;
  superseded: boolean;
  /** Set when the planning request itself failed: such replies carry no context. */
  failure: unknown;
}

export type ConversationEntry = ConversationUserEntry | ConversationReplyEntry;

function clip(text: string): string {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length <= MAX_TURN_CHARS ? flat : `${flat.slice(0, MAX_TURN_CHARS - 1)}…`;
}

/** What the assistant said in one reply, in plain Vietnamese, for the next request's context. */
export function assistantTurnText(entry: ConversationReplyEntry): string | null {
  if (entry.failure !== null) return null;
  const { result, stored } = entry;
  const parts: string[] = [];
  if (result.summary) parts.push(result.summary);
  if (result.questions.length > 0) parts.push(result.questions.join(" "));
  if (result.details && result.details.length > 0) parts.push(result.details.join(" "));
  if (result.steps.length > 0) {
    const steps = result.steps.map(
      (step) =>
        `${step.device_name ?? step.device_id}: ${CAPABILITY_LABEL[step.capability]} ${formatValue(step.capability, step.value)}`,
    );
    parts.push(`Kế hoạch: ${steps.join("; ")}.`);
  }
  if (result.cancelled) parts.push("Đã hủy yêu cầu.");
  else if (entry.superseded) parts.push("(Kế hoạch này đã được thay bằng yêu cầu sau.)");
  else if (stored !== null) parts.push(`(Trạng thái: ${PLAN_STATUS_LABEL[stored.status]}.)`);
  const text = clip(parts.join(" "));
  return text.length > 0 ? text : null;
}

/**
 * The earlier turns to send with the next message: newest last, at most ``MAX_TURNS`` and
 * ``MAX_HISTORY_CHARS`` in total. The oldest turns are dropped first.
 */
export function buildHistory(entries: ConversationEntry[]): ConversationTurn[] {
  const turns: ConversationTurn[] = [];
  for (const entry of entries) {
    if (entry.kind === "user") {
      const text = clip(entry.text);
      if (text) turns.push({ role: "user", text });
    } else {
      const text = assistantTurnText(entry);
      if (text !== null) turns.push({ role: "assistant", text });
    }
  }
  const recent = turns.slice(-MAX_TURNS);
  let total = recent.reduce((sum, turn) => sum + turn.text.length, 0);
  while (total > MAX_HISTORY_CHARS && recent.length > 0) {
    total -= recent.shift()!.text.length;
  }
  return recent;
}
