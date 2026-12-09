import { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import type { AiInteraction, AiPlanStatus, StoredPlan } from "../api/types";
import {
  AI_ERROR_OUTCOMES,
  AI_OUTCOME_LABEL,
  AI_STATUS_LABEL,
  EMPTY_FILTERS,
  NO_DATA,
  STORED_PLAN_LABEL,
  dateTimeLabel,
  formatCount,
  formatMilliseconds,
  interactionOutcome,
  providerLabel,
  type GovernanceFilters,
} from "./format";
import { governanceErrorMessage, useInteractionList } from "./useGovernanceData";

const PAGE_SIZE = 20;

export function InteractionHistory({
  homeId,
  filters,
  onFiltersChange,
  reloadKey,
  onOpenCommands,
}: {
  homeId: string;
  filters: GovernanceFilters;
  onFiltersChange: (next: GovernanceFilters) => void;
  reloadKey: number;
  onOpenCommands: () => void;
}) {
  const list = useInteractionList(homeId, filters, PAGE_SIZE, reloadKey);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected = list.items.find((item) => item.id === selectedId) ?? null;

  return (
    <section className="card gov-panel" aria-labelledby="history-title">
      <header className="gov-panel__head">
        <h2 id="history-title">Lịch sử yêu cầu AI</h2>
        <p className="muted small">
          Bộ lọc trạng thái và nhà cung cấp chỉ áp dụng cho danh sách này. Nội dung yêu cầu và phản hồi thô không được hiển thị.
        </p>
      </header>

      <div className="gov-filters">
        <label className="field">
          <span>Kết quả</span>
          <select
            value={filters.status}
            onChange={(event) => onFiltersChange({ ...filters, status: event.target.value as AiPlanStatus | "" })}
          >
            <option value="">Tất cả</option>
            {(Object.keys(AI_STATUS_LABEL) as AiPlanStatus[]).map((status) => (
              <option key={status} value={status}>
                {AI_STATUS_LABEL[status]}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Nhà cung cấp</span>
          <select
            value={filters.provider}
            onChange={(event) =>
              onFiltersChange({ ...filters, provider: event.target.value as GovernanceFilters["provider"] })
            }
          >
            <option value="">Tất cả</option>
            <option value="gemini">Gemini</option>
            <option value="anthropic">Anthropic</option>
          </select>
        </label>
        <button type="button" className="button button--quiet" onClick={() => onFiltersChange({ ...EMPTY_FILTERS, from: filters.from, to: filters.to })}>
          Xóa bộ lọc danh sách
        </button>
      </div>

      {list.error !== null ? <p className="page-note page-note--error" role="alert">{list.error}</p> : null}

      {list.items.length === 0 && !list.loading && list.error === null ? (
        <p className="muted small">Không có yêu cầu AI nào khớp bộ lọc.</p>
      ) : null}

      {list.items.length > 0 ? (
        <div className="table-wrap">
          <table className="table gov-table">
            <thead>
              <tr>
                <th scope="col">Thời điểm</th>
                <th scope="col">Kết quả</th>
                <th scope="col">Nhà cung cấp</th>
                <th scope="col" className="num">Độ trễ</th>
                <th scope="col" className="num">Token vào / ra</th>
                <th scope="col">Chi tiết</th>
              </tr>
            </thead>
            <tbody>
              {list.items.map((item) => (
                <tr key={item.id} aria-selected={item.id === selectedId}>
                  <td>{dateTimeLabel(item.created_at)}</td>
                  <td>
                    {AI_STATUS_LABEL[item.status]}
                    {AI_ERROR_OUTCOMES.includes(interactionOutcome(item)) ? <span className="gov-badge gov-badge--error">Lỗi</span> : null}
                  </td>
                  <td>{item.provider === null ? "Không có nhà cung cấp" : providerLabel(item.provider)}</td>
                  <td className="num">{formatMilliseconds(item.latency_ms)}</td>
                  <td className="num">
                    {item.input_tokens === null || item.output_tokens === null
                      ? "Chưa báo cáo"
                      : `${formatCount(item.input_tokens)} / ${formatCount(item.output_tokens)}`}
                  </td>
                  <td>
                    <button type="button" className="link-button" onClick={() => setSelectedId(item.id)}>
                      Xem
                      <span className="visually-hidden"> yêu cầu {item.id}</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {list.loading ? <p className="muted small" role="status">Đang tải danh sách…</p> : null}
      {list.nextCursor !== null && !list.loading ? (
        <div className="gov-pager">
          <button type="button" className="button" onClick={list.loadMore}>
            Tải thêm
          </button>
        </div>
      ) : null}

      {selected !== null ? (
        <InteractionDetail homeId={homeId} interaction={selected} onOpenCommands={onOpenCommands} />
      ) : null}
    </section>
  );
}

type PlanLookup = { status: "idle" } | { status: "loading" } | { status: "error"; message: string } | { status: "ready"; plan: StoredPlan };

export function InteractionDetail({
  homeId,
  interaction,
  onOpenCommands,
}: {
  homeId: string;
  interaction: AiInteraction;
  onOpenCommands: () => void;
}) {
  const [plan, setPlan] = useState<PlanLookup>({ status: "idle" });

  useEffect(() => {
    if (interaction.plan_id === null) {
      setPlan({ status: "idle" });
      return;
    }
    const controller = new AbortController();
    setPlan({ status: "loading" });
    apiRequest<StoredPlan>(`/api/v1/homes/${homeId}/plans/${interaction.plan_id}`, { signal: controller.signal })
      .then((data) => setPlan({ status: "ready", plan: data }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setPlan({ status: "error", message: governanceErrorMessage(error) });
      });
    return () => controller.abort();
  }, [homeId, interaction.plan_id]);

  return (
    <aside className="gov-detail" aria-labelledby="detail-title">
      <h3 id="detail-title" className="gov-subtitle">Chi tiết bản ghi</h3>
      <dl className="gov-facts">
        <div>
          <dt>Thời điểm</dt>
          <dd>{dateTimeLabel(interaction.created_at)}</dd>
        </div>
        <div>
          <dt>Kết quả đề xuất</dt>
          <dd>{AI_STATUS_LABEL[interaction.status]}</dd>
        </div>
        <div>
          <dt>Phân loại</dt>
          <dd>{AI_OUTCOME_LABEL[interactionOutcome(interaction)]}</dd>
        </div>
        <div>
          <dt>Mã lỗi</dt>
          <dd>{interaction.error_code ?? "Không có"}</dd>
        </div>
        <div>
          <dt>Mô hình</dt>
          <dd>
            {interaction.provider === null ? "Không có nhà cung cấp" : `${providerLabel(interaction.provider)} · ${interaction.model ?? NO_DATA}`}
          </dd>
        </div>
        <div>
          <dt>Bước đề xuất</dt>
          <dd>
            {interaction.validation.proposed_steps} (cho phép {interaction.validation.allowed}, cần xác nhận{" "}
            {interaction.validation.require_confirmation}, từ chối {interaction.validation.denied})
          </dd>
        </div>
        <div>
          <dt>Phiên bản chính sách</dt>
          <dd>{interaction.policy_version === "unknown" ? "Không xác định (bản ghi cũ)" : interaction.policy_version}</dd>
        </div>
      </dl>

      <h4 className="gov-subtitle">Kế hoạch và thực thi</h4>
      {interaction.plan_id === null ? (
        <p className="muted small">Yêu cầu này không tạo kế hoạch để lưu duyệt. Không có lệnh thiết bị nào từ bản ghi này.</p>
      ) : null}
      {plan.status === "loading" ? <p className="muted small" role="status">Đang tải kế hoạch…</p> : null}
      {plan.status === "error" ? <p className="page-note page-note--error" role="alert">{plan.message}</p> : null}
      {plan.status === "ready" ? (
        <dl className="gov-facts">
          <div>
            <dt>Trạng thái kế hoạch đã lưu</dt>
            <dd>{STORED_PLAN_LABEL[plan.plan.status]}</dd>
          </div>
          <div>
            <dt>Số bước</dt>
            <dd>{plan.plan.steps.length}</dd>
          </div>
        </dl>
      ) : null}
      <p className="muted small">
        "Sẵn sàng" chỉ có nghĩa là các bước đủ điều kiện. Chỉ trạng thái kế hoạch đã lưu và lịch sử lệnh mới cho biết lệnh đã thực thi hay chưa.
      </p>
      <div className="gov-detail__actions">
        <button type="button" className="button button--quiet" onClick={onOpenCommands}>
          Mở lịch sử lệnh
        </button>
      </div>
      <p className="muted small">
        Bằng chứng kiểm toán ghi trong nhật ký sự kiện của nhà. Trang này chưa hiển thị trực tiếp nhật ký đó.
      </p>
      <p className="muted small">
        Bản ghi không lưu nội dung yêu cầu, phản hồi thô, tên hay mã thiết bị, hay khóa API.
      </p>
    </aside>
  );
}
