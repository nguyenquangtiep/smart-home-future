import { describe, expect, it } from "vitest";
import type { PlanResult, StoredPlan } from "../api/types";
import { MAX_HISTORY_CHARS, MAX_TURN_CHARS, MAX_TURNS, assistantTurnText, buildHistory, type ConversationEntry } from "./conversation";
import { isWithdrawable, latestContext, planFailure, supersede, type AssistantEntry, type ReplyEntry } from "./useAssistant";
import { replyHeadline, temporalLabel } from "./assistantPlan";
import { isNearBottom } from "./chatScroll";
import { fillHeight } from "./useViewportFill";

function result(overrides: Partial<PlanResult> = {}): PlanResult {
  return {
    plan_id: "p1",
    status: "clarify",
    summary: "",
    steps: [],
    questions: ["Bạn muốn bật điều hòa phòng nào?"],
    can_run: false,
    provider: "gemini",
    model: "m",
    latency_ms: 1,
    expires_at: null,
    digest: null,
    ...overrides,
  };
}

const AC_PLAN = result({
  plan_id: "p2",
  status: "ready",
  summary: "Bật điều hòa phòng khách, đặt 27 độ.",
  questions: [],
  can_run: true,
  digest: "a".repeat(64),
  expires_at: "2026-12-10T10:10:00Z",
  steps: [
    { device_id: "dev-living-ac", device_name: "Điều hòa phòng khách", capability: "on_off", value: true, why: "", outcome: "allow", reason_code: null, reason_message: null },
    { device_id: "dev-living-ac", device_name: "Điều hòa phòng khách", capability: "target_temperature", value: 27, why: "", outcome: "allow", reason_code: null, reason_message: null },
  ],
});

function reply(r: PlanResult, overrides: Partial<ReplyEntry> = {}): ReplyEntry {
  return { id: r.plan_id, kind: "reply", result: r, stored: null, commands: {}, pending: null, error: null, failure: null, superseded: false, ...overrides };
}

describe("multi-turn context sent with a planning request", () => {
  it("carries the clarification question so 'Phòng khách nha' can be understood", () => {
    const entries: ConversationEntry[] = [
      { kind: "user", text: "Bật điều hòa và đặt nhiệt độ 27 độ." },
      reply(result()),
    ];
    expect(buildHistory(entries)).toEqual([
      { role: "user", text: "Bật điều hòa và đặt nhiệt độ 27 độ." },
      { role: "assistant", text: "Bạn muốn bật điều hòa phòng nào?" },
    ]);
  });

  it("describes a previous plan with its devices and values, so a correction can refer to it", () => {
    const text = assistantTurnText(reply(AC_PLAN));
    expect(text).toContain("Điều hòa phòng khách");
    expect(text).toContain("27°C");
  });

  it("marks replaced and cancelled plans so the model does not repeat them", () => {
    expect(assistantTurnText(reply(AC_PLAN, { superseded: true }))).toContain("đã được thay");
    expect(assistantTurnText(reply(result({ cancelled: true, questions: [], summary: "Đã hủy." })))).toContain("Đã hủy yêu cầu");
  });

  it("leaves out failed requests: they carry no context", () => {
    const failed = reply(result({ summary: "Không kết nối được máy chủ." }), { failure: { kind: "error", retryAfterS: null } });
    expect(buildHistory([{ kind: "user", text: "Bật đèn" }, failed])).toEqual([{ role: "user", text: "Bật đèn" }]);
  });

  it("stays within the server's bounds: turn count, turn size and total size", () => {
    const many: ConversationEntry[] = Array.from({ length: 30 }, (_, i) => ({ kind: "user" as const, text: `yêu cầu ${i}` }));
    const history = buildHistory(many);
    expect(history).toHaveLength(MAX_TURNS);
    expect(history.at(-1)?.text).toBe("yêu cầu 29");

    const long: ConversationEntry[] = Array.from({ length: 9 }, () => ({ kind: "user" as const, text: "x".repeat(2000) }));
    const bounded = buildHistory(long);
    expect(bounded.every((turn) => turn.text.length <= MAX_TURN_CHARS)).toBe(true);
    expect(bounded.reduce((sum, turn) => sum + turn.text.length, 0)).toBeLessThanOrEqual(MAX_HISTORY_CHARS);
  });

  it("starts empty for a new conversation", () => {
    expect(buildHistory([])).toEqual([]);
  });
});

describe("a newer plan supersedes older ones; an old plan is never run implicitly", () => {
  it("marks live plans superseded and withdraws only those still pending", () => {
    const pending = reply(AC_PLAN);
    const approved = reply({ ...AC_PLAN, plan_id: "p3" }, { stored: { status: "approved" } as StoredPlan });
    const done = reply({ ...AC_PLAN, plan_id: "p4" }, { stored: { status: "succeeded" } as StoredPlan });
    const question = reply(result());
    const entries: AssistantEntry[] = [pending, approved, done, question];
    const { entries: next, withdrawn } = supersede(entries);
    expect(withdrawn.map((e) => e.id)).toEqual(["p2"]);
    expect(next.map((e) => (e.kind === "reply" ? e.superseded : null))).toEqual([true, true, false, false]);
  });

  it("does not withdraw a plan twice", () => {
    expect(isWithdrawable(reply(AC_PLAN, { superseded: true }))).toBe(false);
    expect(isWithdrawable(reply(result()))).toBe(false);
  });
});

describe("chat scrolling", () => {
  it("follows new messages only near the bottom", () => {
    expect(isNearBottom(900, 500, 1450)).toBe(true);
    expect(isNearBottom(200, 500, 1450)).toBe(false);
  });

  it("fits the composer above the bottom navigation, and above a virtual keyboard", () => {
    // Phone, no keyboard: viewport 800, page starts at 60, 84px reserved below (padding + nav).
    expect(fillHeight({ top: 60, viewportHeight: 800, viewportOffsetTop: 0, layoutHeight: 800, trailing: 84 })).toBe(656);
    // Keyboard open: the visual viewport shrank to 450; the nav space is behind the keyboard.
    expect(fillHeight({ top: 60, viewportHeight: 450, viewportOffsetTop: 0, layoutHeight: 800, trailing: 84 })).toBe(382);
    // Desktop: only the content padding below.
    expect(fillHeight({ top: 120, viewportHeight: 900, viewportOffsetTop: 0, layoutHeight: 900, trailing: 24 })).toBe(756);
    // Never collapses below a usable height.
    expect(fillHeight({ top: 700, viewportHeight: 800, viewportOffsetTop: 0, layoutHeight: 800, trailing: 84 })).toBe(280);
  });
});

describe("structured context and advisory replies (V5.0.3)", () => {
  const signed = { context: { intent: "control", missing: ["room"] }, context_token: "c".repeat(64) };

  it("echoes the context of the latest answered turn and nothing after a new conversation", () => {
    const user: AssistantEntry = { id: "u1", kind: "user", text: "Bật điều hòa" };
    const first = reply(result({ plan_id: "a", ...signed }));
    const failed = reply(result({ plan_id: "b" }), { failure: { kind: "error", retryAfterS: null } });
    expect(latestContext([user, first, failed])).toEqual(signed);
    expect(latestContext([])).toBeNull();
    // A reply without a signed context (an older server) sends none.
    expect(latestContext([reply(result({ plan_id: "c" }))])).toBeNull();
  });

  it("labels advisory replies with their time and never as runnable", () => {
    const advisory = result({ status: "advisory", can_run: false, temporal: { kind: "future", at: "19:00", day: "today", in_minutes: null } });
    expect(temporalLabel(advisory.temporal)).toBe("19:00 hôm nay");
    expect(temporalLabel({ kind: "future", at: null, day: null, in_minutes: 30 })).toBe("sau 30 phút");
    expect(temporalLabel(null)).toBeNull();
    expect(replyHeadline(advisory, null)).toEqual(["Gợi ý cho sau, chưa thực hiện", "info"]);
    expect(isWithdrawable(reply(advisory))).toBe(false);
  });

  it("includes status answers in the history text", () => {
    const answered = result({ status: "answered", questions: [], summary: "Trạng thái hiện tại:", details: ["Điều hòa phòng khách: đang tắt."] });
    expect(assistantTurnText(reply(answered))).toContain("Điều hòa phòng khách: đang tắt.");
  });

  it("reads the request rate limit with its retry delay", () => {
    const payload = { detail: { code: "PLAN_RATE_LIMITED", message: "Gửi quá nhanh", retry_after_s: 12 } };
    expect(planFailure(payload)).toEqual({ kind: "rate_limited", retryAfterS: 12 });
  });
});
