import { describe, expect, it } from "vitest";
import type { AssistantQuota } from "../api/types";
import {
  allowanceSentence,
  latestRequestGate,
  quotaLine,
  quotaRefreshDelayMs,
  quotaResetLine,
  replyHeadline,
  shouldReloadOnVisible,
} from "./assistantPlan";
import { planFailure } from "./useAssistant";

const QUOTA: AssistantQuota = {
  enabled: true,
  pool: "demo",
  day: "2026-12-09",
  resets_at: "2026-12-10T08:00:00Z",
  timezone: "America/Los_Angeles",
  today: { limit: 10, used: 3, remaining: 7 },
  minute: { limit: 3, used: 0, remaining: 3 },
  personal_remaining: 7,
  shared_limited: false,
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
  it("shows the caller's own remaining attempts when no shared buffer limits them", () => {
    expect(quotaLine(QUOTA)).toBe(
      "Lượt dùng mô hình riêng của bạn còn 7/10 trong ngày AI này. · tối đa 3 lượt trong 60 giây gần nhất",
    );
  });

  it("says when a shared buffer, not the caller's own allowance, is the limit", () => {
    const shared = { ...QUOTA, today: { limit: 10, used: 3, remaining: 2 }, personal_remaining: 7, shared_limited: true };
    expect(quotaLine(shared)).toBe(
      "Hiện chỉ còn 2 lượt dùng mô hình do quỹ dùng chung. Lượt riêng của bạn còn 7/10 trong ngày AI này. · tối đa 3 lượt trong 60 giây gần nhất",
    );
  });

  it("says a spent shared buffer stops new requests while the caller's own allowance remains", () => {
    const spent = { ...QUOTA, today: { limit: 10, used: 3, remaining: 0 }, personal_remaining: 7, shared_limited: true };
    expect(allowanceSentence(spent)).toBe(
      "Quỹ dùng chung đã hết, nên hiện chưa gửi được yêu cầu mới. Lượt riêng của bạn còn 7/10 trong ngày AI này.",
    );
  });

  it("shows the shared pool and the caller's attempts for a private account, with no personal cap", () => {
    const priv: AssistantQuota = {
      ...QUOTA,
      pool: "private",
      today: { limit: 200, used: 2, remaining: 198 },
      personal_remaining: null,
      shared_limited: true,
    };
    expect(quotaLine(priv)).toBe(
      "Quỹ AI chung của tài khoản riêng còn 198/200 lượt dùng mô hình trong ngày AI này; bạn đã dùng 2 lượt. Không có hạn mức riêng cho từng tài khoản. · tối đa 3 lượt trong 60 giây gần nhất",
    );
  });

  it("names the minute limit as a rolling window, separate from the daily sentence", () => {
    const squeezed = { ...QUOTA, minute: { limit: 3, used: 3, remaining: 0 } };
    expect(quotaLine(squeezed)).toBe(
      "Lượt dùng mô hình riêng của bạn còn 7/10 trong ngày AI này. · đã dùng hết 3 lượt trong 60 giây gần nhất, thử lại sau ít phút",
    );
    expect(quotaLine(squeezed)).not.toContain("hôm nay");
  });

  it("says when AI is off and shows nothing before the quota is known", () => {
    expect(quotaLine({ ...QUOTA, enabled: false })).toBe("AI nâng cao chưa bật. Lệnh điều khiển đơn giản vẫn hoạt động.");
    expect(quotaLine(null)).toBeNull();
  });
});

describe("quota reset line", () => {
  it("states the reset in Vietnam time from the server instant, not a fixed provider zone", () => {
    const line = quotaResetLine(QUOTA);
    expect(line).toContain("10/12/2026");
    expect(line).toContain("15:00");
    expect(line).toContain("giờ Việt Nam");
    // The provider zone comes from the server's configuration, never from this UI text.
    expect(line).toContain("America/Los_Angeles");
    expect(line).not.toContain("Thái Bình Dương");
    expect(line).not.toContain("nửa đêm");
  });

  it("converts the same server instant correctly for a non-Pacific configuration", () => {
    // The same instant (08:00 UTC) under another configured zone: Vietnam still shows 15:00 on 10/12.
    const tokyo = { ...QUOTA, timezone: "Asia/Tokyo" };
    const line = quotaResetLine(tokyo);
    expect(line).toContain("10/12/2026");
    expect(line).toContain("15:00");
    expect(line).toContain("Asia/Tokyo");
  });

  it("moves with daylight saving time: 14:00 in Vietnam when Pacific time is on daylight time", () => {
    const summer = { ...QUOTA, resets_at: "2026-07-02T07:00:00Z" };
    expect(quotaResetLine(summer)).toContain("14:00");
  });

  it("does not promise immediate availability after the reset", () => {
    const line = quotaResetLine(QUOTA) ?? "";
    expect(line).toContain("quỹ dùng chung có thể vẫn đã hết");
    expect(line).not.toMatch(/ngay|tức thì/);
  });

  it("shows no reset line when AI is off or the quota is unknown", () => {
    expect(quotaResetLine({ ...QUOTA, enabled: false })).toBeNull();
    expect(quotaResetLine(null)).toBeNull();
  });
});

describe("quota refresh timing", () => {
  const RESET = Date.parse("2026-12-10T08:00:00Z");

  it("schedules one reload just after the server's reset instant", () => {
    // Three hours before the reset: the reload waits for the reset plus a small margin.
    expect(quotaRefreshDelayMs("2026-12-10T08:00:00Z", RESET - 3 * 3_600_000)).toBe(3 * 3_600_000 + 2_000);
  });

  it("never reloads more often than every five seconds once the reset has passed", () => {
    expect(quotaRefreshDelayMs("2026-12-10T08:00:00Z", RESET + 60_000)).toBe(5_000);
    expect(quotaRefreshDelayMs("2026-12-10T08:00:00Z", RESET - 1_000)).toBe(5_000);
  });

  it("reloads on return to the visible tab only when the last load is at least 30 seconds old", () => {
    expect(shouldReloadOnVisible(1_000_000, 1_000_000 + 10_000)).toBe(false);
    expect(shouldReloadOnVisible(1_000_000, 1_000_000 + 30_000)).toBe(true);
    expect(shouldReloadOnVisible(0, 1_000_000)).toBe(true);
  });
});

describe("latest request gate", () => {
  it("lets only the newest overlapping answer win, even when an older one arrives last", () => {
    const gate = latestRequestGate();
    const first = gate.issue();
    const second = gate.issue();
    // The newer answer arrives first and is applied; the older, slower one must be dropped.
    expect(gate.isLatest(second)).toBe(true);
    expect(gate.isLatest(first)).toBe(false);
  });

  it("applies a later request normally when nothing else is pending", () => {
    const gate = latestRequestGate();
    expect(gate.isLatest(gate.issue())).toBe(true);
  });
});
