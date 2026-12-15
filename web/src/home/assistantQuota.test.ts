import { describe, expect, it } from "vitest";
import type { AssistantQuota } from "../api/types";
import {
  latestRequestGate,
  quotaDetailLines,
  quotaLine,
  quotaRefreshDelayMs,
  quotaSummaryLine,
  quotaView,
  quotaWaitNote,
  replyHeadline,
  resetLabelVN,
  shouldReloadOnVisible,
} from "./assistantPlan";
import { planFailure } from "./useAssistant";

// Server answer for: 0 of 10 own attempts used, 7 effectively available today, reset 08:00 UTC
// (15:00 in Vietnam on 10/12/2026). Example from the product request: "Lượt riêng: 10/10 ...".
const QUOTA: AssistantQuota = {
  enabled: true,
  pool: "demo",
  day: "2026-12-09",
  resets_at: "2026-12-10T08:00:00Z",
  timezone: "America/Los_Angeles",
  personal: { used: 0, limit: 10, remaining: 10 },
  available_now: { today: 7, rolling_minute: 3, in_flight: false },
  rolling_minute_limit: 3,
  today: { limit: 10, used: 0, remaining: 7 },
  minute: { limit: 3, used: 0, remaining: 3 },
  personal_remaining: 10,
  shared_limited: true,
  in_flight: false,
};
// 10:00 in Vietnam on the same day as the reset.
const SAME_DAY_NOW = Date.parse("2026-12-10T03:00:00Z");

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

describe("quota summary line (primary contract)", () => {
  it("shows own remaining, effective daily availability and the reset in Vietnam time", () => {
    expect(quotaSummaryLine(QUOTA, SAME_DAY_NOW)).toBe("Lượt riêng: 10/10 · Hiện dùng được: 7 · Đặt lại: 15:00 giờ VN");
  });

  it("keeps a private account's own attempts apart from the shared pool, with no personal cap", () => {
    const priv: AssistantQuota = {
      ...QUOTA,
      pool: "private",
      personal: { used: 2, limit: null, remaining: null },
      available_now: { today: 198, rolling_minute: 3, in_flight: false },
      today: { limit: 200, used: 2, remaining: 198 },
      personal_remaining: null,
    };
    expect(quotaSummaryLine(priv, SAME_DAY_NOW)).toBe(
      "Lượt riêng: đã dùng 2 (không có hạn mức riêng) · Hiện dùng được: 198 · Đặt lại: 15:00 giờ VN",
    );
  });

  it("shows zero available when the shared daily limit is exhausted, even with own allowance left", () => {
    const exhausted = { ...QUOTA, available_now: { today: 0, rolling_minute: 3, in_flight: false } };
    expect(quotaSummaryLine(exhausted, SAME_DAY_NOW)).toBe("Lượt riêng: 10/10 · Hiện dùng được: 0 · Đặt lại: 15:00 giờ VN");
  });

  it("adds the date only when the reset falls on another Vietnam calendar day", () => {
    const eveningBefore = Date.parse("2026-12-09T10:00:00Z"); // 17:00 in Vietnam on 9/12, reset is 10/12
    expect(quotaSummaryLine(QUOTA, eveningBefore)).toContain("Đặt lại: 15:00 ngày 10/12 giờ VN");
  });

  it("uses no IANA identifier, no ellipsis and no 'hôm nay' in visible quota text", () => {
    const text = [quotaSummaryLine(QUOTA, SAME_DAY_NOW), ...quotaDetailLines(QUOTA, SAME_DAY_NOW)].join(" ");
    expect(text).not.toMatch(/[A-Za-z]+\/[A-Za-z_]+/);
    expect(text).not.toMatch(/\.\.\.|…/);
    expect(text).not.toContain("hôm nay");
  });

  it("maps a legacy-only answer to the same meaning", () => {
    const legacy = { ...QUOTA, personal: undefined, available_now: undefined, rolling_minute_limit: undefined };
    const view = quotaView(legacy);
    expect(view).toMatchObject({ personalUsed: 0, personalLimit: 10, personalRemaining: 10, availableToday: 7 });
    expect(quotaSummaryLine(legacy, SAME_DAY_NOW)).toBe(quotaSummaryLine(QUOTA, SAME_DAY_NOW));
  });

  it("says when AI is off and shows nothing before the quota is known", () => {
    expect(quotaLine({ ...QUOTA, enabled: false })).toBe("AI nâng cao chưa bật. Lệnh điều khiển đơn giản vẫn hoạt động.");
    expect(quotaLine(null)).toBeNull();
  });
});

describe("quota waiting notes and details", () => {
  it("names a running own attempt as the reason a second one is refused", () => {
    expect(quotaWaitNote({ ...QUOTA, available_now: { today: 7, rolling_minute: 3, in_flight: true } })).toContain(
      "đang chạy",
    );
  });

  it("names the rolling 60-second limit as temporary pressure, not a daily shortage", () => {
    const squeezed = { ...QUOTA, available_now: { today: 7, rolling_minute: 0, in_flight: false } };
    expect(quotaWaitNote(squeezed)).toBe("Đã dùng hết 3 lượt trong 60 giây gần nhất. Thử lại sau ít phút.");
    expect(quotaWaitNote(QUOTA)).toBeNull();
  });

  it("explains each number in plain text, with the reset and the rolling window kept apart", () => {
    const [own, available, minute, reset] = quotaDetailLines(QUOTA, SAME_DAY_NOW);
    expect(own).toContain("Lượt riêng");
    expect(available).toContain("sau khi trừ quỹ dùng chung");
    expect(minute).toContain("Đây là giới hạn tạm thời, không phải hết lượt trong ngày");
    expect(reset).toContain("15:00 giờ VN");
  });
});

describe("reset label in Vietnam time", () => {
  it("formats the server instant in Vietnam time, whatever the provider zone", () => {
    expect(resetLabelVN("2026-12-10T08:00:00Z", SAME_DAY_NOW)).toBe("15:00 giờ VN");
  });

  it("uses daylight saving time from the instant: 14:00 in Vietnam on 2 July", () => {
    expect(resetLabelVN("2026-07-02T07:00:00Z", Date.parse("2026-07-02T01:00:00Z"))).toBe("14:00 giờ VN");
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
