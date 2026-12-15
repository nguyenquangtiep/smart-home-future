import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { QuotaSummary } from "../api/types";
import { QuotaBody } from "./QuotaPanel";

const LIMITS: QuotaSummary["limits"] = {
  provider_daily: 500,
  provider_per_minute: 15,
  provider_tokens_per_minute: 250000,
  reserved_daily: 100,
  global_daily: 400,
  global_per_minute: 10,
  private_daily: 200,
  demo_daily: 200,
  visitor_daily: 10,
  visitor_per_minute: 3,
  concurrency: 1,
  tokens_per_minute: 200000,
  max_prompt_chars: 40000,
};

const POOL = {
  in_flight: 0,
  released: 0,
  estimated_tokens: 5000,
  reported_attempts: 2,
  reported_input_tokens: 600,
  reported_output_tokens: 120,
};

const DEMO_POOL: QuotaSummary["pools"][number] = {
  ...POOL,
  pool: "demo",
  daily: { limit: 200, used: 2, remaining: 198 },
  completed: 2,
  denied: 4,
  token_reporting_coverage: 1,
};

const SYSTEM_VIEW: QuotaSummary = {
  enabled: true,
  visibility: "system",
  day: "2026-12-09",
  resets_at: "2026-12-10T08:00:00Z",
  timezone: "America/Los_Angeles",
  system: {
    daily: { limit: 400, used: 5, remaining: 395 },
    minute: { limit: 10, used: 1, remaining: 9 },
    tokens_minute: { limit: 200000, used: 1200, remaining: 198800 },
  },
  pools: [
    { ...POOL, pool: "private", daily: { limit: 200, used: 3, remaining: 197 }, completed: 3, denied: 0, token_reporting_coverage: 2 / 3 },
    DEMO_POOL,
  ],
  denied: [{ pool: "demo", scope: "visitor_day", count: 4 }],
  provider_attempts: 5,
  limits: LIMITS,
};

describe("AI quota section", () => {
  it("shows system budgets, both pools, refusals and the reserve to a private owner", () => {
    const html = renderToStaticMarkup(<QuotaBody data={SYSTEM_VIEW} />);
    expect(html).toContain("AI nâng cao đang bật");
    expect(html).toContain("Lượt gọi trong ngày AI (toàn hệ thống)");
    expect(html).toContain("Tài khoản riêng");
    expect(html).toContain("Phiên dùng thử công khai");
    expect(html).toContain("Khách dùng thử hết lượt ngày");
    expect(html).toContain("67%");
    expect(html).toContain("để dành");
  });

  it("never renders private usage or system totals in the demo view", () => {
    const demo: QuotaSummary = {
      ...SYSTEM_VIEW,
      visibility: "demo",
      system: null,
      pools: [DEMO_POOL],
      provider_attempts: 2,
    };
    const html = renderToStaticMarkup(<QuotaBody data={demo} />);
    expect(html).not.toContain("Tài khoản riêng");
    expect(html).not.toContain("toàn hệ thống");
    expect(html).toContain("số liệu tài khoản riêng được ẩn");
  });

  it("states clearly that AI is off", () => {
    const html = renderToStaticMarkup(
      <QuotaBody data={{ ...SYSTEM_VIEW, enabled: false, denied: [], provider_attempts: 0 }} />,
    );
    expect(html).toContain("AI nâng cao chưa bật");
    expect(html).toContain("chưa có yêu cầu nào bị từ chối");
  });
});
