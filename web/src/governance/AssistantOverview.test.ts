import { describe, expect, it } from "vitest";
import type { AssistantQuota, GovernanceSummary, QuotaAllowance, QuotaPool } from "../api/types";
import { overviewWarnings } from "./AssistantOverview";

const allowance = (remaining: number): QuotaAllowance => ({ limit: 10, used: 10 - remaining, remaining });

const quota = (overrides: Partial<Pick<AssistantQuota, "enabled" | "pool">> & { remaining?: number } = {}): AssistantQuota => ({
  enabled: true,
  pool: "private" as QuotaPool,
  day: "2026-12-10",
  resets_at: "2026-12-11T07:00:00+07:00",
  timezone: "Asia/Ho_Chi_Minh",
  today: allowance(overrides.remaining ?? 7),
  minute: allowance(5),
  in_flight: false,
  ...overrides,
});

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
    expect(warnings[0]?.text).toContain("Đã hết lượt AI hôm nay");
  });

  it("stays quiet when nothing needs attention, and never reads the shared pool", () => {
    expect(overviewWarnings(quota(), summary())).toEqual([]);
    expect(overviewWarnings(null, null)).toEqual([]);
  });
});
