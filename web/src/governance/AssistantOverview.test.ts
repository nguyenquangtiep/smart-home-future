import { describe, expect, it } from "vitest";
import type { GovernanceSummary, PoolQuota, QuotaAllowance, QuotaPool, QuotaSummary } from "../api/types";
import { overviewWarnings, personalPool } from "./AssistantOverview";

const allowance = (remaining: number): QuotaAllowance => ({ limit: 10, used: 10 - remaining, remaining });

const pool = (name: QuotaPool, remaining: number): PoolQuota => ({
  pool: name,
  daily: allowance(remaining),
  in_flight: 0,
  completed: 0,
  released: 0,
  denied: 0,
  estimated_tokens: 0,
  reported_attempts: 0,
  reported_input_tokens: 0,
  reported_output_tokens: 0,
  token_reporting_coverage: null,
});

const quota = (overrides: Partial<Pick<QuotaSummary, "enabled" | "visibility" | "pools">> = {}): QuotaSummary => ({
  enabled: true,
  visibility: "system",
  day: "2026-12-10",
  resets_at: "2026-12-11T07:00:00+07:00",
  timezone: "Asia/Ho_Chi_Minh",
  system: null,
  pools: [pool("private", 7)],
  denied: [],
  provider_attempts: 3,
  limits: {
    provider_daily: 200,
    provider_per_minute: 5,
    provider_tokens_per_minute: 1000,
    reserved_daily: 0,
    global_daily: 200,
  } as QuotaSummary["limits"],
  ...overrides,
});

const summary = (overrides: Partial<Pick<GovernanceSummary, "provider_failure_count">> = {}): GovernanceSummary =>
  ({ provider_failure_count: 0, ...overrides }) as GovernanceSummary;

describe("personal allowance", () => {
  it("shows a demo visitor only the demo pool", () => {
    const data = quota({ visibility: "demo", pools: [pool("demo", 4), pool("private", 99)] });
    expect(personalPool(data)?.daily.remaining).toBe(4);
  });
});

describe("overview warnings", () => {
  it("treats an intentionally disabled AI as information, not an error", () => {
    const off = overviewWarnings(quota({ enabled: false }), summary());
    expect(off).toEqual([expect.objectContaining({ tone: "info" })]);
    expect(off[0]?.text).toContain("có chủ đích");
  });

  it("reports a provider failure as a warning with the count", () => {
    const failing = overviewWarnings(quota(), summary({ provider_failure_count: 2 }));
    expect(failing).toEqual([expect.objectContaining({ tone: "warning" })]);
    expect(failing[0]?.text).toContain("lỗi 2 lần");
  });

  it("warns when the personal allowance is used up, with the reset time", () => {
    const warnings = overviewWarnings(quota({ pools: [pool("private", 0)] }), summary());
    expect(warnings).toEqual([expect.objectContaining({ tone: "warning" })]);
    expect(warnings[0]?.text).toContain("Đã hết lượt AI hôm nay");
  });

  it("stays quiet when nothing needs attention", () => {
    expect(overviewWarnings(quota(), summary())).toEqual([]);
  });
});
