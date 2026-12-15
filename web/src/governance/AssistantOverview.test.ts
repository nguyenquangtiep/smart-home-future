import { describe, expect, it } from "vitest";
import type { AssistantQuota, GovernanceSummary, PersonalUsage, QuotaPool } from "../api/types";
import { quotaSummaryLine } from "../home/assistantPlan";
import { overviewWarnings } from "./AssistantOverview";

const NOW = Date.parse("2026-12-10T03:00:00Z"); // 10:00 in Vietnam, 10/12/2026

interface Overrides {
  enabled?: boolean;
  pool?: QuotaPool;
  personal?: PersonalUsage;
  availableToday?: number;
}

/** A demo visitor by default: 10 own daily attempts, 7 effectively available. */
const quota = (overrides: Overrides = {}): AssistantQuota => {
  const personal = overrides.personal ?? { used: 0, limit: 10, remaining: 10 };
  const available = overrides.availableToday ?? 7;
  return {
    enabled: overrides.enabled ?? true,
    pool: overrides.pool ?? "demo",
    day: "2026-12-10",
    resets_at: "2026-12-10T08:00:00Z",
    timezone: "America/Los_Angeles",
    personal,
    available_now: { today: available, rolling_minute: 3, in_flight: false },
    rolling_minute_limit: 3,
    today: { limit: 10, used: personal.used, remaining: available },
    minute: { limit: 3, used: 0, remaining: 3 },
    personal_remaining: personal.remaining,
    shared_limited: personal.remaining !== null && available < personal.remaining,
    in_flight: false,
  };
};

const summary = (overrides: Partial<Pick<GovernanceSummary, "provider_failure_count">> = {}): GovernanceSummary =>
  ({ provider_failure_count: 0, ...overrides }) as GovernanceSummary;

describe("overview warnings", () => {
  it("treats an AI tier that is off as information, and says the deterministic assistant still works", () => {
    const off = overviewWarnings(quota({ enabled: false }), summary());
    expect(off).toEqual([expect.objectContaining({ tone: "info" })]);
    expect(off[0]?.text).toContain("Lệnh điều khiển đơn giản vẫn hoạt động");
    expect(off[0]?.text).not.toContain("tắt");
  });

  it("reports a provider failure as a warning with the count", () => {
    const failing = overviewWarnings(quota(), summary({ provider_failure_count: 2 }));
    expect(failing).toEqual([expect.objectContaining({ tone: "warning" })]);
    expect(failing[0]?.text).toContain("lỗi 2 lần");
  });

  it("warns when the caller's own daily allowance is used up, with the reset time", () => {
    const warnings = overviewWarnings(
      quota({ personal: { used: 10, limit: 10, remaining: 0 }, availableToday: 0 }),
      summary(),
    );
    expect(warnings).toEqual([expect.objectContaining({ tone: "warning" })]);
    expect(warnings[0]?.text).toContain("Lượt riêng của bạn đã hết trong ngày AI này");
    expect(warnings[0]?.text).toContain("Ngày AI đặt lại lúc");
    expect(warnings[0]?.text).toContain("giờ VN");
    expect(warnings[0]?.text).not.toContain("hôm nay");
  });

  it("names a spent shared buffer as shared, not as the caller's own use, and promises no immediate room", () => {
    // Own allowance has 10 left; the shared daily buffer is empty.
    const warnings = overviewWarnings(quota({ availableToday: 0 }), summary());
    expect(warnings[0]?.text).toContain("Quỹ dùng chung đã hết trong ngày AI này");
    expect(warnings[0]?.text).toContain("sau mốc đó quỹ có thể vẫn đã hết");
    expect(warnings[0]?.text).not.toContain("của bạn");
  });

  it("treats a private pool that is empty as shared, since no personal cap exists", () => {
    const warnings = overviewWarnings(
      quota({ pool: "private", personal: { used: 2, limit: null, remaining: null }, availableToday: 0 }),
      summary(),
    );
    expect(warnings[0]?.text).toContain("Quỹ dùng chung đã hết");
  });

  it("shows the caller's own line and effective availability on the basic card", () => {
    expect(quotaSummaryLine(quota(), NOW)).toBe("Lượt riêng: 10/10 · Hiện dùng được: 7 · Đặt lại: 15:00 giờ VN");
  });

  it("stays quiet when nothing needs attention, and never reads the shared pool", () => {
    expect(overviewWarnings(quota(), summary())).toEqual([]);
    expect(overviewWarnings(null, null)).toEqual([]);
  });
});
