import { describe, expect, it } from "vitest";
import {
  EMPTY_FILTERS,
  NO_DATA,
  formatCount,
  formatMilliseconds,
  formatPercent,
  formatProviderRate,
  historyQuery,
  interactionOutcome,
  NOT_APPLICABLE,
  providerLabel,
  rangeError,
  summaryQuery,
} from "./format";

describe("formatting never turns missing data into a number", () => {
  it("shows no-data text for null metrics", () => {
    expect(formatPercent(null)).toBe(NO_DATA);
    expect(formatMilliseconds(null)).toBe(NO_DATA);
    expect(formatCount(null)).toBe(NO_DATA);
  });

  it("keeps a small non-zero error rate visible instead of rounding it to 0%", () => {
    expect(formatPercent(0.004)).toBe("0.4%");
    expect(formatPercent(0)).toBe("0%");
    expect(formatPercent(0.5)).toBe("50%");
    expect(formatPercent(1)).toBe("100%");
  });

  it("formats counts and latency with Vietnamese separators and units", () => {
    expect(formatCount(1234)).toBe("1.234");
    expect(formatMilliseconds(250)).toBe("250 ms");
  });

  it("labels providers without guessing an unrecorded one", () => {
    expect(providerLabel("gemini")).toBe("Gemini");
    expect(providerLabel("unknown")).toBe("Không xác định");
  });
});

describe("query building and range validation", () => {
  it("omits empty filters so the API applies none", () => {
    expect(historyQuery(EMPTY_FILTERS, null, 20)).toBe("limit=20");
    expect(historyQuery({ ...EMPTY_FILTERS, status: "clarify", from: "2026-12-01" }, "abc", 10)).toBe(
      "limit=10&status=clarify&from=2026-12-01&cursor=abc",
    );
  });

  it("sends no range when none is chosen, so the summary covers all retained data", () => {
    expect(summaryQuery(EMPTY_FILTERS)).toBe("");
    expect(summaryQuery({ from: "2026-12-01", to: "" })).toBe("?from=2026-12-01");
  });

  it("refuses a range that starts after it ends", () => {
    expect(rangeError({ from: "2026-12-05", to: "2026-12-01" })).not.toBeNull();
    expect(rangeError({ from: "2026-12-01", to: "2026-12-01" })).toBeNull();
    expect(rangeError({ from: "", to: "2026-12-01" })).toBeNull();
  });
});

describe("daily activity fills calendar gaps", () => {
  it("returns every day between the first and last day, with zeros for quiet days", async () => {
    const { fillDays } = await import("./charts");
    expect(
      fillDays([
        { day: "2026-12-01", count: 2 },
        { day: "2026-12-03", count: 1 },
      ]),
    ).toEqual([
      { day: "2026-12-01", count: 2 },
      { day: "2026-12-02", count: 0 },
      { day: "2026-12-03", count: 1 },
    ]);
    expect(fillDays([])).toEqual([]);
  });
});

describe("interaction outcomes follow the backend evidence rules", () => {
  const base = { status: "ready" as const, error_code: null, provider: "gemini" as const, model: "m" };

  it("tells disabled AI apart from a provider failure", () => {
    expect(interactionOutcome({ status: "llm_unavailable", error_code: "provider_disabled", provider: null, model: null })).toBe("ai_disabled");
    expect(interactionOutcome({ ...base, status: "llm_unavailable", error_code: "rate_limited" })).toBe("provider_failure");
    expect(interactionOutcome({ ...base, status: "invalid_output", error_code: "invalid_output" })).toBe("invalid_output");
    expect(interactionOutcome({ ...base, status: "rejected" })).toBe("policy_rejected");
    expect(interactionOutcome(base)).toBe("planned");
  });

  it("keeps records without enough evidence unknown", () => {
    expect(interactionOutcome({ status: "llm_unavailable", error_code: null, provider: null, model: null })).toBe("unknown");
    expect(interactionOutcome({ ...base, status: "llm_unavailable", error_code: "provider_disabled" })).toBe("unknown");
    expect(interactionOutcome({ ...base, provider: null })).toBe("unknown");
  });

  it("shows not applicable when no provider call exists", () => {
    expect(formatProviderRate(null, 0)).toBe(NOT_APPLICABLE);
    expect(formatProviderRate(0, 2)).toBe("0%");
  });
});
