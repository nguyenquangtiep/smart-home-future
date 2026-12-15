import { describe, expect, it } from "vitest";
import type { AssistantQuota, GovernanceSummary, QuotaAllowance, QuotaPool } from "../api/types";
import { allowanceSentence } from "../home/assistantPlan";
import { overviewWarnings } from "./AssistantOverview";

const allowance = (remaining: number): QuotaAllowance => ({ limit: 10, used: 10 - remaining, remaining });

const quota = (
  overrides: Partial<Pick<AssistantQuota, "enabled" | "pool" | "shared_limited">> & { remaining?: number } = {},
): AssistantQuota => {
  const { remaining, ...rest } = overrides;
  return {
    enabled: true,
    pool: "private" as QuotaPool,
    day: "2026-12-10",
    resets_at: "2026-12-11T07:00:00+07:00",
    timezone: "Asia/Ho_Chi_Minh",
    today: allowance(remaining ?? 7),
    minute: allowance(5),
    personal_remaining: 7,
    shared_limited: false,
    in_flight: false,
    ...rest,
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

  it("warns when the caller's own allowance is used up, with the reset time", () => {
    const warnings = overviewWarnings(quota({ remaining: 0 }), summary());
    expect(warnings).toEqual([expect.objectContaining({ tone: "warning" })]);
    expect(warnings[0]?.text).toContain("Lượt riêng của bạn đã hết trong ngày AI này");
    expect(warnings[0]?.text).toContain("Ngày AI đặt lại lúc");
    expect(warnings[0]?.text).toContain("giờ Việt Nam");
    expect(warnings[0]?.text).not.toContain("hôm nay");
  });

  it("names a spent shared buffer as shared, not as the caller's own use, and promises no immediate room", () => {
    const warnings = overviewWarnings(quota({ remaining: 0, shared_limited: true }), summary());
    expect(warnings[0]?.text).toContain("Quỹ dùng chung đã hết trong ngày AI này");
    expect(warnings[0]?.text).toContain("sau mốc đó quỹ có thể vẫn đã hết");
    expect(warnings[0]?.text).not.toContain("của bạn");
  });

  it("shows the caller's own sentence, separate from any shared buffer, on the basic card", () => {
    const sentence = allowanceSentence(quota({ remaining: 7 }));
    expect(sentence).toBe("Lượt dùng mô hình riêng của bạn còn 7/10 trong ngày AI này.");
  });

  it("stays quiet when nothing needs attention, and never reads the shared pool", () => {
    expect(overviewWarnings(quota(), summary())).toEqual([]);
    expect(overviewWarnings(null, null)).toEqual([]);
  });
});
