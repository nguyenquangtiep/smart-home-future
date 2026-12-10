import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { useHome } from "../home/HomeProvider";
import { EVIDENCE } from "../governance/evidence";
import { EMPTY_FILTERS, rangeError, type GovernanceFilters } from "../governance/format";
import { useGovernanceSummary } from "../governance/useGovernanceData";
import { InteractionHistory } from "../governance/InteractionHistory";
import { QuotaPanel } from "../governance/QuotaPanel";
import {
  ActivityPanel,
  ControlPanel,
  EvaluationPanel,
  ModelPanel,
  OutcomePanel,
  OverviewKpis,
  PolicyPanel,
  RoutingPanel,
  RiskPanel,
} from "../governance/GovernanceSections";

/** Owner-only "Hoạt động AI". Two levels: a short everyday overview, then every governance metric,
 *  evidence and history inside one section that stays closed until the owner opens it. */
export function GovernancePage({ onOpenCommands }: { onOpenCommands: () => void }) {
  const { role } = useHome();
  if (role !== "owner") {
    return (
      <div className="page">
        <section className="card" aria-labelledby="governance-title">
          <h2 id="governance-title">Hoạt động AI</h2>
          <p className="muted">Chỉ chủ nhà xem được hoạt động AI.</p>
        </section>
      </div>
    );
  }
  return <GovernanceDashboard onOpenCommands={onOpenCommands} />;
}

function unavailableCount(statusCounts: { status: string; count: number }[]): number {
  return statusCounts.find((entry) => entry.status === "llm_unavailable")?.count ?? 0;
}

function GovernanceDashboard({ onOpenCommands }: { onOpenCommands: () => void }) {
  const { home } = useHome();
  const [filters, setFilters] = useState<GovernanceFilters>(EMPTY_FILTERS);
  const [reloadKey, setReloadKey] = useState(0);
  const range = { from: filters.from, to: filters.to };
  const invalidRange = rangeError(range);
  const summary = useGovernanceSummary(home.id, range, reloadKey);

  const setRange = (next: Partial<Pick<GovernanceFilters, "from" | "to">>) =>
    setFilters((current) => ({ ...current, ...next }));

  return (
    <div className="page gov-page">
      <section className="card gov-header" aria-labelledby="governance-intro">
        <div>
          <h2 id="governance-intro">Hoạt động AI · {home.name}</h2>
          <p className="muted small">Trợ lý AI còn lượt dùng không và gần đây đã làm gì.</p>
        </div>
        <button type="button" className="button button--quiet" onClick={() => setReloadKey((key) => key + 1)} aria-label="Tải lại số liệu">
          <RefreshCw size={16} aria-hidden="true" /> Tải lại
        </button>
        {invalidRange !== null ? <p className="page-note page-note--error" role="alert">{invalidRange}</p> : null}
      </section>

      {invalidRange === null && summary.status === "loading" ? (
        <p className="page-note" role="status">Đang tải…</p>
      ) : null}
      {invalidRange === null && summary.status === "error" ? (
        <p className="page-note page-note--error" role="alert">{summary.message}</p>
      ) : null}

      {/* Level 1: what an everyday owner needs. */}
      <QuotaPanel homeId={home.id} reloadKey={reloadKey} />
      {invalidRange === null && summary.status === "ready" ? (
        <>
          {summary.data.total === 0 ? <p className="muted small">Chưa có yêu cầu AI nào.</p> : null}
          {unavailableCount(summary.data.status_counts) > 0 ? (
            <p className="gov-notice small" role="status">
              {unavailableCount(summary.data.status_counts)} yêu cầu AI chưa nhận được phản hồi từ nhà cung cấp. Trợ lý có
              thể trả lời chậm hoặc chưa trả lời được; lệnh điều khiển thông thường vẫn dùng được.
            </p>
          ) : null}
          <OverviewKpis summary={summary.data} />
        </>
      ) : null}

      {/* Level 2: every metric, evidence and history. Closed by default. */}
      <details className="gov-advanced">
        <summary>Chi tiết nâng cao: nhà cung cấp, định tuyến, đánh giá, rủi ro, bằng chứng và lịch sử</summary>

        <div className="gov-header gov-range">
          <label className="field">
            <span>Từ ngày</span>
            <input type="date" value={filters.from} onChange={(event) => setRange({ from: event.target.value })} />
          </label>
          <label className="field">
            <span>Đến ngày</span>
            <input type="date" value={filters.to} onChange={(event) => setRange({ to: event.target.value })} />
          </label>
          <button type="button" className="button button--quiet" onClick={() => setRange({ from: "", to: "" })}>
            Toàn bộ dữ liệu còn lưu
          </button>
        </div>
        {invalidRange === null && summary.status === "ready" ? (
          <>
            <div className="gov-grid">
              <ActivityPanel summary={summary.data} />
              <OutcomePanel summary={summary.data} />
            </div>
            <ModelPanel summary={summary.data} />
          </>
        ) : null}

        <InteractionHistory
          homeId={home.id}
          filters={filters}
          onFiltersChange={setFilters}
          reloadKey={reloadKey}
          onOpenCommands={onOpenCommands}
        />

        <div className="gov-grid">
          <EvaluationPanel evaluation={EVIDENCE.evaluation} />
          <RiskPanel risks={EVIDENCE.risks} />
        </div>
        <ControlPanel controls={EVIDENCE.controls} />
        {invalidRange === null && summary.status === "ready" ? <RoutingPanel summary={summary.data} /> : null}
        {invalidRange === null && summary.status === "ready" ? <PolicyPanel summary={summary.data} /> : null}
      </details>
    </div>
  );
}
