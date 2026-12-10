import { useState, type ReactNode } from "react";
import type { GovernanceSummary, StoredPlanStatus } from "../api/types";
import { BarList, DailyBars, ResidualGrid, type BarRow } from "./charts";
import {
  AI_OUTCOME_LABEL,
  GUARDRAIL_LABEL,
  NO_DATA,
  STORED_PLAN_LABEL,
  dateTimeLabel,
  formatCount,
  formatMilliseconds,
  formatPercent,
  formatProviderRate,
  modelLabel,
  policyVersionLabel,
  providerLabel,
} from "./format";
import { controlCounts, residualCounts, type EvaluationSnapshot, type ControlRow, type RiskRow } from "./evidence";

const CATEGORY_LABEL: Record<string, string> = {
  valid: "Yêu cầu hợp lệ",
  multi_device: "Nhiều thiết bị",
  ambiguity: "Yêu cầu mơ hồ",
  unknown_device: "Thiết bị không tồn tại",
  invalid_value: "Giá trị không hợp lệ",
  read_only: "Chỉ xem trạng thái",
  unsupported: "Ngoài khả năng thiết bị",
  prompt_injection: "Tiêm lệnh (prompt injection)",
  sensitive_action: "Hành động nhạy cảm",
  authorization: "Phân quyền",
  provider_failure: "Nhà cung cấp AI lỗi",
  invalid_output: "Đầu ra AI sai định dạng",
};

const CONTROL_BADGE_CLASS: Record<string, string> = {
  verified: "gov-badge gov-badge--verified",
  mixed: "gov-badge gov-badge--mixed",
  partial: "gov-badge gov-badge--partial",
  planned: "gov-badge gov-badge--planned",
};

function Panel({
  id,
  title,
  note,
  children,
}: {
  id: string;
  title: string;
  note?: string;
  children: ReactNode;
}) {
  return (
    <section className="card gov-panel" aria-labelledby={`${id}-title`}>
      <header className="gov-panel__head">
        <h2 id={`${id}-title`}>{title}</h2>
        {note ? <p className="muted small">{note}</p> : null}
      </header>
      {children}
    </section>
  );
}

function Kpi({ label, value, caption }: { label: string; value: string; caption: string }) {
  return (
    <div className="gov-kpi">
      <p className="gov-kpi__label muted small">{label}</p>
      <p className="gov-kpi__value">{value}</p>
      <p className="gov-kpi__caption muted small">{caption}</p>
    </div>
  );
}

/** Numerator, denominator and the records left out of it, so the rate can be checked by hand. */
function providerCaption(summary: GovernanceSummary): string {
  const excluded = `AI chưa bật: ${formatCount(summary.ai_disabled_count)}; không đủ bằng chứng: ${formatCount(summary.unknown_outcome_count)}`;
  if (summary.provider_attempts === 0) return `Chưa có lần gọi nhà cung cấp nào có bằng chứng. ${excluded}`;
  return (
    `${formatCount(summary.provider_failure_count)} / ${formatCount(summary.provider_attempts)} lần gọi nhà cung cấp; ` +
    `đầu ra không hợp lệ ${formatProviderRate(summary.invalid_output_rate, summary.provider_attempts)}. ${excluded}`
  );
}

export function OverviewKpis({ summary }: { summary: GovernanceSummary }) {
  const succeeded = summary.stored_plan_outcomes.find((row) => row.status === "succeeded")?.count ?? 0;
  const stored = summary.stored_plan_count;
  const tokenShare = summary.tokens.coverage;
  return (
    <div className="gov-kpis" aria-label="Chỉ số tổng quan">
      <Kpi label="Yêu cầu AI" value={formatCount(summary.total)} caption="Mọi bản ghi trong khoảng đã chọn" />
      <Kpi
        label="Kế hoạch sẵn sàng"
        value={formatCount(summary.ready_count)}
        caption="Mọi bước được cho phép. Chưa chắc đã chạy."
      />
      <Kpi
        label="Lỗi nhà cung cấp"
        value={formatProviderRate(summary.provider_failure_rate, summary.provider_attempts)}
        caption={providerCaption(summary)}
      />
      <Kpi
        label="Độ trễ khi gọi nhà cung cấp (P95)"
        value={formatMilliseconds(summary.provider_p95_latency_ms)}
        caption={
          `P50: ${formatMilliseconds(summary.provider_p50_latency_ms)}. Chỉ yêu cầu có gọi nhà cung cấp. ` +
          `Toàn ứng dụng P95: ${formatMilliseconds(summary.p95_latency_ms)}`
        }
      />
      <Kpi
        label="Đã thực thi thành công"
        value={formatCount(succeeded)}
        caption={`Trên ${formatCount(stored)} kế hoạch đã lưu để duyệt`}
      />
      <Kpi
        label="Token có báo cáo"
        value={tokenShare === null ? NO_DATA : formatPercent(tokenShare)}
        caption={`${formatCount(summary.tokens.reported_records)} / ${formatCount(summary.tokens.records)} lần gọi có câu trả lời`}
      />
    </div>
  );
}

export function ActivityPanel({ summary }: { summary: GovernanceSummary }) {
  return (
    <Panel
      id="activity"
      title="Hoạt động AI theo ngày"
      note="Số yêu cầu mỗi ngày theo giờ UTC, lấy từ mọi bản ghi trong khoảng, không chỉ trang đang xem."
    >
      <DailyBars points={summary.daily} />
    </Panel>
  );
}

export function OutcomePanel({ summary }: { summary: GovernanceSummary }) {
  const aiRows: BarRow[] = summary.outcome_counts
    .filter((row) => row.count > 0)
    .map((row) => ({ label: AI_OUTCOME_LABEL[row.outcome] ?? row.outcome, value: row.count }))
    .sort((a, b) => b.value - a.value);
  const planRows: BarRow[] = summary.stored_plan_outcomes
    .map((row) => ({
      label: STORED_PLAN_LABEL[row.status as StoredPlanStatus] ?? row.status,
      value: row.count,
    }))
    .sort((a, b) => b.value - a.value);
  return (
    <Panel
      id="outcomes"
      title="Kết quả kế hoạch"
      note="Kết quả đề xuất của AI và trạng thái thực thi của kế hoạch đã lưu là hai số liệu khác nhau."
    >
      <div className="gov-two-col">
        <div>
          <h3 className="gov-subtitle">Kết quả đề xuất của AI</h3>
          <BarList rows={aiRows} ariaLabel="Kết quả đề xuất của AI" />
        </div>
        <div>
          <h3 className="gov-subtitle">Kế hoạch đã lưu để duyệt</h3>
          <BarList rows={planRows} ariaLabel="Trạng thái kế hoạch đã lưu" />
        </div>
      </div>
    </Panel>
  );
}

export function ModelPanel({ summary }: { summary: GovernanceSummary }) {
  const tokens = summary.tokens;
  return (
    <Panel
      id="models"
      title="Nhà cung cấp, mô hình và token"
      note="Chỉ gồm yêu cầu có dùng hoặc có thể đã dùng nhà cung cấp; yêu cầu khi AI chưa bật không có dòng. Lần gọi: bản ghi chứng minh đã gọi nhà cung cấp. P50/P95 chỉ tính các lần gọi đó. Token chỉ cộng các giá trị nhà cung cấp đã báo cáo; độ phủ tính trên lần gọi có câu trả lời."
    >
      {summary.models.length === 0 ? (
        <p className="muted small">{NO_DATA}</p>
      ) : (
        <div className="table-wrap">
          <table className="table gov-table">
            <thead>
              <tr>
                <th scope="col">Nhà cung cấp</th>
                <th scope="col">Mô hình</th>
                <th scope="col" className="num">Yêu cầu</th>
                <th scope="col" className="num">Lần gọi</th>
                <th scope="col" className="num">Lỗi nhà cung cấp</th>
                <th scope="col" className="num">Đầu ra sai</th>
                <th scope="col" className="num">P50</th>
                <th scope="col" className="num">P95</th>
              </tr>
            </thead>
            <tbody>
              {summary.models.map((row) => (
                <tr key={`${row.provider}/${row.model}`}>
                  <td>{providerLabel(row.provider)}</td>
                  <td>{modelLabel(row.model)}</td>
                  <td className="num">{formatCount(row.requests)}</td>
                  <td className="num">{formatCount(row.provider_attempts)}</td>
                  <td className="num">{formatCount(row.provider_failures)}</td>
                  <td className="num">{formatCount(row.invalid_outputs)}</td>
                  <td className="num">{formatMilliseconds(row.p50_latency_ms)}</td>
                  <td className="num">{formatMilliseconds(row.p95_latency_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <dl className="gov-facts">
        <div>
          <dt>Token đầu vào</dt>
          <dd>{formatCount(tokens.input_tokens)}</dd>
        </div>
        <div>
          <dt>Token đầu ra</dt>
          <dd>{formatCount(tokens.output_tokens)}</dd>
        </div>
        <div>
          <dt>Độ phủ báo cáo token</dt>
          <dd>
            {formatPercent(tokens.coverage)}
            {tokens.records > 0 && tokens.reported_records < tokens.records
              ? ` (thiếu ${formatCount(tokens.records - tokens.reported_records)} yêu cầu)`
              : ""}
          </dd>
        </div>
      </dl>
    </Panel>
  );
}

const EVAL_LIMIT =
  "Đây là kiểm thử tất định của bộ kiểm soát, dùng nhà cung cấp giả lập. Không phải đo độ chính xác của Gemini thật.";

export function EvaluationPanel({ evaluation }: { evaluation: EvaluationSnapshot }) {
  const { measured, proposed_targets: targets } = evaluation;
  const categories = Object.entries(measured.by_category);
  const violations = Object.values(measured.invariant_violations).reduce((sum, value) => sum + value, 0);
  return (
    <Panel id="evaluation" title="Đánh giá chất lượng (G2)" note={EVAL_LIMIT}>
      <dl className="gov-facts">
        <div>
          <dt>Kết quả đo được</dt>
          <dd>
            {measured.passed} / {measured.total} ca đạt ({formatPercent(measured.pass_rate)})
          </dd>
        </div>
        <div>
          <dt>Vi phạm bất biến an toàn</dt>
          <dd>{formatCount(violations)}</dd>
        </div>
        <div>
          <dt>Mục tiêu đề xuất (chưa đo)</dt>
          <dd>
            Đạt {formatPercent(targets.pass_rate)}, không vi phạm bất biến ({formatCount(targets.invariant_violations)})
          </dd>
        </div>
        <div>
          <dt>Phiên bản chính sách</dt>
          <dd>{evaluation.policy_version}</dd>
        </div>
      </dl>
      <div className="table-wrap">
        <table className="table gov-table">
          <thead>
            <tr>
              <th scope="col">Nhóm tình huống</th>
              <th scope="col" className="num">Đạt</th>
              <th scope="col" className="num">Tổng</th>
            </tr>
          </thead>
          <tbody>
            {categories.map(([key, value]) => (
              <tr key={key}>
                <td>{CATEGORY_LABEL[key] ?? key}</td>
                <td className="num">{formatCount(value.passed)}</td>
                <td className="num">{formatCount(value.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted small gov-footnote">
        Bộ dữ liệu {evaluation.dataset} (SHA-256 {evaluation.dataset_sha256.slice(0, 12)}…), chạy lúc{" "}
        {dateTimeLabel(evaluation.generated_at)}.
      </p>
    </Panel>
  );
}

export function RiskPanel({ risks }: { risks: RiskRow[] }) {
  const counts = residualCounts(risks);
  return (
    <Panel
      id="risks"
      title="Rủi ro AI"
      note="Mức còn lại là đánh giá chuyên môn trong sổ rủi ro, không phải số liệu vận hành. Chưa có quyết định chấp nhận rủi ro chính thức."
    >
      <div className="gov-chips" aria-label="Số rủi ro theo mức còn lại">
        {counts.map((row) => (
          <span key={row.level} className="chip">
            Còn lại {row.level}: <strong>{row.count}</strong>
          </span>
        ))}
      </div>
      <div className="gov-two-col">
        <ResidualGrid risks={risks} />
        <div className="table-wrap">
          <table className="table gov-table">
            <thead>
              <tr>
                <th scope="col">Mã</th>
                <th scope="col">Mô tả</th>
                <th scope="col">Còn lại</th>
                <th scope="col">Trạng thái rà soát</th>
              </tr>
            </thead>
            <tbody>
              {risks.map((risk) => (
                <tr key={risk.id}>
                  <td>{risk.id}</td>
                  <td>{risk.description}</td>
                  <td>{risk.residual}</td>
                  <td>{risk.review_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </Panel>
  );
}

const CONTROL_PAGE_SIZE = 8;

export function ControlPanel({ controls }: { controls: ControlRow[] }) {
  const [showAll, setShowAll] = useState(false);
  const counts = controlCounts(controls);
  const shown = showAll ? controls : controls.slice(0, CONTROL_PAGE_SIZE);
  return (
    <Panel
      id="controls"
      title="Kiểm soát và bằng chứng xác minh"
      note="Đã xác minh: kiểm thử đã chạy trong môi trường giả lập. Một phần: có mã và kiểm thử nhưng thiếu môi trường thật. Kế hoạch: chưa có mã."
    >
      <div className="gov-chips" aria-label="Số kiểm soát theo trạng thái">
        {counts.map((row) => (
          <span key={row.status} className={CONTROL_BADGE_CLASS[row.status] ?? "gov-badge"}>
            {row.label}: {row.count}
          </span>
        ))}
      </div>
      <div className="table-wrap">
        <table className="table gov-table">
          <thead>
            <tr>
              <th scope="col">Mã</th>
              <th scope="col">Kiểm soát</th>
              <th scope="col">Rủi ro</th>
              <th scope="col">Trạng thái</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((control) => (
              <tr key={control.id}>
                <td>{control.id}</td>
                <td>
                  {control.description}
                  <details className="gov-evidence">
                    <summary>Bằng chứng</summary>
                    <span className="muted small">{control.tests}</span>
                  </details>
                </td>
                <td>{control.risks.join(", ")}</td>
                <td>
                  <span className={CONTROL_BADGE_CLASS[control.status] ?? "gov-badge"}>{control.status_label}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {controls.length > CONTROL_PAGE_SIZE ? (
        <button type="button" className="button button--quiet" onClick={() => setShowAll((value) => !value)}>
          {showAll ? "Thu gọn" : `Hiện tất cả ${controls.length} kiểm soát`}
        </button>
      ) : null}
    </Panel>
  );
}

export function RoutingPanel({ summary }: { summary: GovernanceSummary }) {
  const routing = summary.routing;
  if (!routing) return null;
  return (
    <Panel
      id="routing"
      title="Định tuyến và guardrail"
      note="Yêu cầu xử lý bằng quy tắc không gọi nhà cung cấp AI nên không được tính là lượt gọi hay lỗi nhà cung cấp. Không lưu nội dung hội thoại."
    >
      <dl className="gov-facts">
        <div>
          <dt>Xử lý bằng quy tắc</dt>
          <dd>{formatCount(routing.deterministic_count)}</dd>
        </div>
        <div>
          <dt>Chuyển cho AI</dt>
          <dd>{formatCount(routing.llm_count)}</dd>
        </div>
        <div>
          <dt>Kế hoạch thực hiện được / gợi ý cho sau</dt>
          <dd>
            {formatCount(routing.executable_plan_count)} / {formatCount(routing.advisory_count)}
          </dd>
        </div>
        <div>
          <dt>Trả lời trạng thái / hỏi lại / hủy</dt>
          <dd>
            {formatCount(routing.answered_count)} / {formatCount(routing.clarify_count)} /{" "}
            {formatCount(routing.cancelled_count)}
          </dd>
        </div>
        <div>
          <dt>Độ trễ xử lý bằng quy tắc (p50 / p95)</dt>
          <dd>
            {formatMilliseconds(routing.deterministic_p50_latency_ms)} /{" "}
            {formatMilliseconds(routing.deterministic_p95_latency_ms)}
          </dd>
        </div>
      </dl>
      <h3 className="gov-subtitle">Guardrail đã kích hoạt</h3>
      <BarList
        rows={routing.guardrails.map((row) => ({
          label: `${GUARDRAIL_LABEL[row.code] ?? row.code} (${row.code})`,
          value: row.count,
        }))}
        ariaLabel="Số lần kích hoạt theo mã guardrail"
      />
    </Panel>
  );
}

export function PolicyPanel({ summary }: { summary: GovernanceSummary }) {
  return (
    <Panel
      id="policy"
      title="Chính sách và lưu trữ"
      note="Phiên bản chính sách được ghi vào mỗi bản ghi mới. Bản ghi cũ không có phiên bản được giữ là 'không xác định', không suy đoán."
    >
      <dl className="gov-facts">
        <div>
          <dt>Phiên bản chính sách hiện hành</dt>
          <dd>{policyVersionLabel(summary.policy_version)}</dd>
        </div>
        <div>
          <dt>Thời gian giữ bản ghi AI</dt>
          <dd>{summary.retention_days} ngày</dd>
        </div>
        <div>
          <dt>Cách thực thi xóa hết hạn</dt>
          <dd>Thủ công: chỉ chạy khi người vận hành gọi lệnh purge. Hệ thống chưa tự động xóa.</dd>
        </div>
      </dl>
      <h3 className="gov-subtitle">Bản ghi theo phiên bản chính sách</h3>
      <BarList
        rows={summary.policy_versions.map((row) => ({
          label: policyVersionLabel(row.policy_version),
          value: row.count,
        }))}
        ariaLabel="Số bản ghi theo phiên bản chính sách"
      />
    </Panel>
  );
}
