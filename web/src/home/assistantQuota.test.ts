import { describe, expect, it } from "vitest";
import type { AssistantQuota } from "../api/types";
import { quotaLine, replyHeadline } from "./assistantPlan";
import { planFailure } from "./useAssistant";

const QUOTA: AssistantQuota = {
  enabled: true,
  pool: "demo",
  day: "2026-12-09",
  resets_at: "2026-12-10T08:00:00Z",
  timezone: "America/Los_Angeles",
  today: { limit: 10, used: 3, remaining: 7 },
  minute: { limit: 3, used: 0, remaining: 3 },
  in_flight: false,
};

describe("assistant reply states", () => {
  it("tells disabled AI apart from a provider failure", () => {
    expect(replyHeadline({ status: "llm_unavailable", provider: null, can_run: false }, null)).toEqual([
      "AI chưa bật",
      "neutral",
    ]);
    expect(replyHeadline({ status: "llm_unavailable", provider: "gemini", can_run: false }, null)).toEqual([
      "Lỗi nhà cung cấp AI",
      "danger",
    ]);
  });

  it("shows a quota refusal and an unreadable quota as their own states", () => {
    const base = { status: "llm_unavailable" as const, provider: null, can_run: false };
    expect(replyHeadline(base, { kind: "quota_exceeded" })[0]).toBe("Đã hết lượt AI");
    expect(replyHeadline(base, { kind: "quota_unavailable" })[0]).toBe("Chưa kiểm tra được hạn mức AI");
    expect(replyHeadline(base, { kind: "too_large" })[0]).toBe("Yêu cầu quá dài");
  });

  it("keeps the planner's own labels for real replies", () => {
    expect(replyHeadline({ status: "ready", provider: "gemini", can_run: true }, null)).toEqual([
      "Sẵn sàng để thực hiện",
      "info",
    ]);
  });
});

describe("quota refusal parsing", () => {
  it("reads the code and the retry delay from a 429 answer", () => {
    const payload = {
      detail: { code: "AI_QUOTA_EXCEEDED", message: "Bạn đã dùng hết lượt.", scope: "visitor_day", retry_after_s: 42 },
    };
    expect(planFailure(payload)).toEqual({ kind: "quota_exceeded", retryAfterS: 42 });
  });

  it("falls back to a generic error without a known code or delay", () => {
    expect(planFailure({ detail: { code: "FORBIDDEN_ROLE", message: "x" } })).toEqual({ kind: "error", retryAfterS: null });
    expect(planFailure(null)).toEqual({ kind: "error", retryAfterS: null });
    expect(planFailure({ detail: { code: "AI_QUOTA_UNAVAILABLE", message: "x" } }).kind).toBe("quota_unavailable");
  });
});

describe("quota line", () => {
  it("shows the remaining demo allowance", () => {
    expect(quotaLine(QUOTA)).toBe("Còn 7/10 lượt dùng thử hôm nay · tối đa 3 lượt/phút");
  });

  it("says when AI is off and shows nothing before the quota is known", () => {
    expect(quotaLine({ ...QUOTA, enabled: false })).toBe("AI nâng cao chưa bật. Lệnh điều khiển đơn giản vẫn hoạt động.");
    expect(quotaLine(null)).toBeNull();
  });

  it("uses the private wording for private accounts", () => {
    expect(quotaLine({ ...QUOTA, pool: "private", today: { limit: 200, used: 0, remaining: 200 } })).toContain(
      "200/200 lượt AI",
    );
  });
});
