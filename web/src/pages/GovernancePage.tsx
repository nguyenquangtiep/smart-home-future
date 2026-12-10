import { useState, type ReactNode } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { useHome } from "../home/HomeProvider";
import { EVIDENCE } from "../governance/evidence";
import { EMPTY_FILTERS, rangeError, type GovernanceFilters } from "../governance/format";
import { useGovernanceSummary } from "../governance/useGovernanceData";
import { InteractionHistory } from "../governance/InteractionHistory";
import { QuotaPanel, useQuotaSummary } from "../governance/QuotaPanel";
import { AssistantOverview, useAssistantAllowance } from "../governance/AssistantOverview";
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
import type { GovernanceSummary } from "../api/types";

type View = "overview" | "advanced";
type AdvancedTab = "overview" | "model" | "risks" | "controls" | "history";

const TABS: { id: AdvancedTab; label: string }[] = [
  { id: "overview", label: "Tổng quan" },
  { id: "model", label: "Mô hình" },
  { id: "risks", label: "Rủi ro" },
  { id: "controls", label: "Kiểm soát" },
  { id: "history", label: "Lịch sử" },
];

/** Owner-only "Hoạt động AI". The default view is a short overview. "Chi tiết kỹ thuật" opens a
 *  separate view with tabs: only the selected tab's content is rendered. */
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

function GovernanceDashboard({ onOpenCommands }: { onOpenCommands: () => void }) {
  const { home } = useHome();
  const [view, setView] = useState<View>("overview");
  const [tab, setTab] = useState<AdvancedTab>("overview");
  const [filters, setFilters] = useState<GovernanceFilters>(EMPTY_FILTERS);
  const [reloadKey, setReloadKey] = useState(0);
  const range = { from: filters.from, to: filters.to };
  const invalidRange = rangeError(range);
  const summary = useGovernanceSummary(home.id, range, reloadKey);
  const quota = useQuotaSummary(home.id, reloadKey);
  const allowance = useAssistantAllowance(home.id, reloadKey);
  const ready: GovernanceSummary | null = invalidRange === null && summary.status === "ready" ? summary.data : null;

  const setRange = (next: Partial<Pick<GovernanceFilters, "from" | "to">>) =>
    setFilters((current) => ({ ...current, ...next }));

  return (
    <div className="page gov-page">
      <section className="card gov-header" aria-labelledby="governance-intro">
        <div>
          {view === "overview" ? (
            <>
              <h2 id="governance-intro">Hoạt động AI · {home.name}</h2>
              <p className="muted small">Trợ lý AI còn lượt dùng không và gần đây đã làm gì.</p>
            </>
          ) : (
            <>
              <h2 id="governance-intro">Chi tiết kỹ thuật · {home.name}</h2>
              <p className="muted small">Số liệu nhà cung cấp, rủi ro, kiểm soát và lịch sử đầy đủ.</p>
            </>
          )}
        </div>
        <div className="gov-header__actions">
          {view === "advanced" ? (
            <button type="button" className="button button--quiet" onClick={() => setView("overview")}>
              <ArrowLeft size={16} aria-hidden="true" /> Tổng quan
            </button>
          ) : null}
          <button type="button" className="button button--quiet" onClick={() => setReloadKey((key) => key + 1)} aria-label="Tải lại số liệu">
            <RefreshCw size={16} aria-hidden="true" /> Tải lại
          </button>
        </div>
        {invalidRange !== null ? <p className="page-note page-note--error" role="alert">{invalidRange}</p> : null}
      </section>

      {view === "overview" ? (
        <>
          {invalidRange === null && summary.status === "loading" ? <p className="page-note" role="status">Đang tải…</p> : null}
          {invalidRange === null && summary.status === "error" ? (
            <p className="page-note page-note--error" role="alert">{summary.message}</p>
          ) : null}
          <AssistantOverview allowance={allowance} summary={ready} />
          <button type="button" className="button button--quiet gov-open-advanced" onClick={() => setView("advanced")}>
            Xem chi tiết kỹ thuật
          </button>
        </>
      ) : (
        <>
          <div className="gov-range" role="group" aria-label="Khoảng thời gian">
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

          <div className="gov-tabs" role="tablist" aria-label="Phần chi tiết kỹ thuật">
            {TABS.map((item) => (
              <button
                key={item.id}
                id={`gov-tab-${item.id}`}
                type="button"
                role="tab"
                aria-selected={tab === item.id}
                aria-controls="gov-tabpanel"
                className={tab === item.id ? "gov-tab gov-tab--active" : "gov-tab"}
                onClick={() => setTab(item.id)}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div id="gov-tabpanel" role="tabpanel" aria-labelledby={`gov-tab-${tab}`} className="gov-tabpanel">
            {tab === "history" ? (
              <InteractionHistory
                homeId={home.id}
                filters={filters}
                onFiltersChange={setFilters}
                reloadKey={reloadKey}
                onOpenCommands={onOpenCommands}
              />
            ) : (
              <WithSummary summary={ready} loading={summary.status === "loading" && invalidRange === null}>
                {(data) => <TabBody tab={tab} data={data} quota={quota} />}
              </WithSummary>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function WithSummary({
  summary,
  loading,
  children,
}: {
  summary: GovernanceSummary | null;
  loading: boolean;
  children: (data: GovernanceSummary) => ReactNode;
}) {
  if (summary === null) return <p className="page-note" role="status">{loading ? "Đang tải…" : "Không có số liệu cho khoảng này."}</p>;
  return <>{children(summary)}</>;
}

function TabBody({
  tab,
  data,
  quota,
}: {
  tab: Exclude<AdvancedTab, "history">;
  data: GovernanceSummary;
  quota: Parameters<typeof QuotaPanel>[0]["state"];
}) {
  if (tab === "overview") {
    return (
      <>
        <QuotaPanel state={quota} />
        <OverviewKpis summary={data} />
        <div className="gov-grid">
          <ActivityPanel summary={data} />
          <OutcomePanel summary={data} />
        </div>
      </>
    );
  }
  if (tab === "model") {
    return (
      <>
        <ModelPanel summary={data} />
        <RoutingPanel summary={data} />
        <EvaluationPanel evaluation={EVIDENCE.evaluation} />
      </>
    );
  }
  if (tab === "risks") {
    return <RiskPanel risks={EVIDENCE.risks} />;
  }
  return (
    <>
      <ControlPanel controls={EVIDENCE.controls} />
      <PolicyPanel summary={data} />
    </>
  );
}
