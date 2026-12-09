import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { GovernanceSummary } from "../api/types";
import { ControlPanel, EvaluationPanel, ModelPanel, OverviewKpis, PolicyPanel, RiskPanel } from "./GovernanceSections";
import { ResidualGrid } from "./charts";
import { EVIDENCE } from "./evidence";
import { NO_DATA } from "./format";

const EMPTY_SUMMARY: GovernanceSummary = {
  from_date: null,
  to_date: null,
  policy_version: "1.0.0",
  total: 0,
  status_counts: [],
  ready_count: 0,
  stored_plan_count: 0,
  stored_plan_outcomes: [],
  error_count: 0,
  error_rate: null,
  p50_latency_ms: null,
  p95_latency_ms: null,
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

  it("shows every control with a text status, planned controls included", () => {
    const html = renderToStaticMarkup(<ControlPanel controls={EVIDENCE.controls} />);
    expect(html).toContain("Kế hoạch");
    expect(html).toContain("Đã xác minh");
    for (const control of EVIDENCE.controls) expect(html).toContain(control.id);
  });

  it("renders the residual grid as an accessible table", () => {
    const html = renderToStaticMarkup(<ResidualGrid risks={EVIDENCE.risks} />);
    expect(html).toContain('role="table"');
    expect(html).toContain('role="columnheader"');
  });
});
