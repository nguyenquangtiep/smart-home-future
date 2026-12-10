import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { useHome } from "../home/HomeProvider";
import { EVIDENCE } from "../governance/evidence";
import { EMPTY_FILTERS, NO_DATA, rangeError, type GovernanceFilters } from "../governance/format";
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

/** Owner-only AI governance dashboard. Non-owners get a notice and no request is sent. */
export function GovernancePage({ onOpenCommands }: { onOpenCommands: () => void }) {
  const { role } = useHome();
  if (role !== "owner") {
    return (
      <div className="page">
        <section className="card" aria-labelledby="governance-title">
          <h2 id="governance-title">Quản trị AI</h2>
          <p className="muted">Chỉ chủ nhà xem được trang quản trị AI.</p>
        </section>
      </div>
    );
  }
  return <GovernanceDashboard onOpenCommands={onOpenCommands} />;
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
          <h2 id="governance-intro">Quản trị AI của nhà {home.name}</h2>
          <p className="muted small">
            Số liệu vận hành tính trên mọi bản ghi trong khoảng đã chọn. Đánh giá chất lượng và rủi ro là bằng chứng từ tài liệu,
            được ghi rõ nguồn trong từng mục. Số liệu vận hành không phải độ chính xác của mô hình AI.
          </p>
        </div>
        <div className="gov-range">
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
          <button type="button" className="button button--quiet" onClick={() => setReloadKey((key) => key + 1)} aria-label="Tải lại số liệu">
            <RefreshCw size={16} aria-hidden="true" /> Tải lại
          </button>
        </div>
        {invalidRange !== null ? <p className="page-note page-note--error" role="alert">{invalidRange}</p> : null}
      </section>

      {invalidRange === null && summary.status === "loading" ? (
        <p className="page-note" role="status">Đang tải số liệu vận hành…</p>
      ) : null}
      {invalidRange === null && summary.status === "error" ? (
        <p className="page-note page-note--error" role="alert">{summary.message}</p>
      ) : null}

      {invalidRange === null && summary.status === "ready" ? (
        <>
          {summary.data.total === 0 ? (
            <p className="muted small gov-empty">
              Chưa có yêu cầu AI nào trong khoảng này. Chỉ số bên dưới hiển thị {NO_DATA.toLowerCase()} thay vì 0 để tránh hiểu nhầm.
            </p>
          ) : null}
          <OverviewKpis summary={summary.data} />
          <div className="gov-grid">
            <ActivityPanel summary={summary.data} />
            <OutcomePanel summary={summary.data} />
          </div>
          <ModelPanel summary={summary.data} />
        </>
      ) : null}

      <QuotaPanel homeId={home.id} reloadKey={reloadKey} />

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
    </div>
  );
}
