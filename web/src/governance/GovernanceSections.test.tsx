import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { GovernanceSummary } from "../api/types";
import { ControlPanel, EvaluationPanel, ModelPanel, OverviewKpis, PolicyPanel, RiskPanel, RoutingPanel } from "./GovernanceSections";
import { ResidualGrid } from "./charts";
import { EVIDENCE } from "./evidence";
import { NOT_APPLICABLE, NO_DATA } from "./format";

const EMPTY_SUMMARY: GovernanceSummary = {
  from_date: null,
  to_date: null,
  policy_version: "1.0.0",
  total: 0,
  status_counts: [],
  ready_count: 0,
  stored_plan_count: 0,
  stored_plan_outcomes: [],
  outcome_counts: [],
  provider_attempts: 0,
  provider_failure_count: 0,
  provider_failure_rate: null,
  invalid_output_count: 0,
  invalid_output_rate: null,
  ai_disabled_count: 0,
  unknown_outcome_count: 0,
  p50_latency_ms: null,
  p95_latency_ms: null,
  provider_p50_latency_ms: null,
  provider_p95_latency_ms: null,
  models: [],
  tokens: { records: 0, reported_records: 0, coverage: null, input_tokens: null, output_tokens: null },
  daily: [],
  policy_versions: [{ policy_version: "unknown", count: 3 }],
  retention_days: 180,
  retention_enforcement: "manual",
};

describe("empty operational data never shows as zero", () => {
  it("renders no-data text for every missing rate and latency", () => {
    const html = renderToStaticMarkup(<OverviewKpis summary={EMPTY_SUMMARY} />);
    expect(html).toContain(NO_DATA);
    expect(html).not.toContain(">0%<");
    expect(html).not.toContain(">0 ms<");
  });

  it("shows token coverage as no data when no record exists", () => {
    const html = renderToStaticMarkup(<ModelPanel summary={EMPTY_SUMMARY} />);
    expect(html).toContain(NO_DATA);
  });

  it("labels old records whose policy version is unknown instead of guessing", () => {
    const html = renderToStaticMarkup(<PolicyPanel summary={EMPTY_SUMMARY} />);
    expect(html).toContain("Không xác định (bản ghi cũ)");
    expect(html).toContain("Thủ công");
    expect(html).toContain("180 ngày");
  });
});

const outcomes = (counts: Partial<Record<string, number>>): GovernanceSummary["outcome_counts"] =>
  (["planned", "policy_rejected", "no_plan", "invalid_output", "provider_failure", "ai_disabled", "unknown"] as const).map(
    (outcome) => ({ outcome, count: counts[outcome] ?? 0 }),
  );

describe("provider error rate counts only evidenced provider calls", () => {
  it("shows not applicable, not an error rate, when AI is disabled", () => {
    const summary: GovernanceSummary = {
      ...EMPTY_SUMMARY,
      total: 3,
      outcome_counts: outcomes({ ai_disabled: 3 }),
      ai_disabled_count: 3,
    };
    const html = renderToStaticMarkup(<OverviewKpis summary={summary} />);
    expect(html).toContain("Lỗi nhà cung cấp");
    expect(html).toContain(NOT_APPLICABLE);
    expect(html).toContain("AI chưa bật: 3");
    expect(html).not.toContain("100%");
    expect(html).not.toContain("Lỗi hệ thống");
  });

  it("shows numerator and denominator for mixed outcomes", () => {
    const summary: GovernanceSummary = {
      ...EMPTY_SUMMARY,
      total: 8,
      outcome_counts: outcomes({ planned: 1, policy_rejected: 1, no_plan: 1, invalid_output: 1, provider_failure: 1, ai_disabled: 2, unknown: 1 }),
      provider_attempts: 5,
      provider_failure_count: 1,
      provider_failure_rate: 0.2,
      invalid_output_count: 1,
      invalid_output_rate: 0.2,
      ai_disabled_count: 2,
      unknown_outcome_count: 1,
    };
    const html = renderToStaticMarkup(<OverviewKpis summary={summary} />);
    expect(html).toContain(">20%<");
    expect(html).toContain("1 / 5 lần gọi nhà cung cấp");
    expect(html).toContain("không đủ bằng chứng: 1");
  });

  it("shows a zero rate when every provider call succeeded", () => {
    const summary: GovernanceSummary = {
      ...EMPTY_SUMMARY,
      total: 2,
      outcome_counts: outcomes({ planned: 2 }),
      provider_attempts: 2,
      provider_failure_rate: 0,
      invalid_output_rate: 0,
    };
    const html = renderToStaticMarkup(<OverviewKpis summary={summary} />);
    expect(html).toContain(">0%<");
    expect(html).not.toContain(NOT_APPLICABLE);
  });
});

describe("evidence is labelled with its limits", () => {
  it("states that the evaluation is deterministic control testing, not live model quality", () => {
    const html = renderToStaticMarkup(<EvaluationPanel evaluation={EVIDENCE.evaluation} />);
    expect(html).toContain("Không phải đo độ chính xác của Gemini thật");
    expect(html).toContain("Mục tiêu đề xuất (chưa đo)");
    expect(html).toContain(`${EVIDENCE.evaluation.measured.passed} / ${EVIDENCE.evaluation.measured.total} ca đạt`);
  });

  it("shows risk acceptance as not decided", () => {
    const html = renderToStaticMarkup(<RiskPanel risks={EVIDENCE.risks} />);
    expect(html).toContain("Chưa có quyết định chấp nhận rủi ro chính thức");
  });

  it("pages the control table and offers every control, with planned controls labelled", () => {
    const html = renderToStaticMarkup(<ControlPanel controls={EVIDENCE.controls} />);
    expect(html).toContain("Kế hoạch");
    expect(html).toContain("Đã xác minh");
    // The first page is short; the rest is one click away, never dropped.
    expect(html).toContain(`Hiện tất cả ${EVIDENCE.controls.length} kiểm soát`);
    for (const control of EVIDENCE.controls.slice(0, 8)) expect(html).toContain(control.id);
  });

  it("renders the residual grid as an accessible table", () => {
    const html = renderToStaticMarkup(<ResidualGrid risks={EVIDENCE.risks} />);
    expect(html).toContain('role="table"');
    expect(html).toContain('role="columnheader"');
  });

  it("separates provider-attempt latency from application latency", () => {
    const summary: GovernanceSummary = {
      ...EMPTY_SUMMARY,
      total: 3,
      p50_latency_ms: 2,
      p95_latency_ms: 900,
      provider_p50_latency_ms: null,
      provider_p95_latency_ms: null,
    };
    const disabledOnly = renderToStaticMarkup(<OverviewKpis summary={summary} />);
    expect(disabledOnly).toContain("Độ trễ khi gọi nhà cung cấp (P95)");
    expect(disabledOnly).toContain("Toàn ứng dụng P95: 900 ms");
    const called = renderToStaticMarkup(
      <OverviewKpis summary={{ ...summary, provider_p50_latency_ms: 700, provider_p95_latency_ms: 850 }} />,
    );
    expect(called).toContain("850 ms");
  });
});

describe("routing panel (V5.0.3)", () => {
  it("separates rule-handled requests from AI calls and names guardrails", () => {
    const summary = {
      ...EMPTY_SUMMARY,
      routing: {
        routes: [{ route: "deterministic" as const, count: 5 }, { route: "llm" as const, count: 2 }, { route: "unknown" as const, count: 0 }],
        deterministic_count: 5,
        llm_count: 2,
        executable_plan_count: 3,
        advisory_count: 1,
        answered_count: 1,
        clarify_count: 1,
        cancelled_count: 1,
        guardrails: [{ code: "TEMPORAL_ADVISORY", count: 1 }],
        deterministic_p50_latency_ms: 4,
        deterministic_p95_latency_ms: 9,
      },
    };
    const html = renderToStaticMarkup(<RoutingPanel summary={summary} />);
    expect(html).toContain("Xử lý bằng quy tắc");
    expect(html).toContain("Ý định tương lai, chỉ gợi ý (TEMPORAL_ADVISORY)");
    expect(html).toContain("không được tính là lượt gọi");
  });

  it("renders nothing for an older server without routing data", () => {
    expect(renderToStaticMarkup(<RoutingPanel summary={EMPTY_SUMMARY} />)).toBe("");
  });
});
