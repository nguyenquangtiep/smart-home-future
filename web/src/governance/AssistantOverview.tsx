import { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import type { AssistantQuota, GovernanceSummary } from "../api/types";
import { quotaSummaryLine, quotaView, resetLabelVN } from "../home/assistantPlan";
import { formatCount } from "./format";

export interface OverviewWarning {
  tone: "warning" | "info";
  text: string;
}

export type AllowanceState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: AssistantQuota };

/** The caller's own assistant allowance (GET /ai-quota). Shared pool totals stay in advanced governance. */
export function useAssistantAllowance(homeId: string, reloadKey: number): AllowanceState {
  const [state, setState] = useState<AllowanceState>({ status: "loading" });
  useEffect(() => {
    const controller = new AbortController();
    setState({ status: "loading" });
    apiRequest<AssistantQuota>(`/api/v1/homes/${homeId}/ai-quota`, { signal: controller.signal })
      .then((data) => setState({ status: "ready", data }))
      .catch(() => {
        if (controller.signal.aborted) return;
        setState({ status: "error", message: "Không tải được hạn mức trợ lý. Hãy thử lại." });
      });
    return () => controller.abort();
  }, [homeId, reloadKey]);
  return state;
}

/**
 * Actionable warnings for the everyday view. A provider failure is a fault to report. The advanced
 * AI being off on purpose is information: the deterministic assistant still works.
 */
export function overviewWarnings(allowance: AssistantQuota | null, summary: GovernanceSummary | null): OverviewWarning[] {
  const warnings: OverviewWarning[] = [];
  if (allowance !== null && !allowance.enabled) {
    warnings.push({
      tone: "info",
      text: "AI nâng cao chưa bật, nên yêu cầu phức tạp chưa được gửi tới nhà cung cấp. Lệnh điều khiển đơn giản vẫn hoạt động.",
    });
  }
  if (summary !== null && summary.provider_failure_count > 0) {
    warnings.push({
      tone: "warning",
      text: `Nhà cung cấp AI lỗi ${formatCount(summary.provider_failure_count)} lần trong khoảng đã chọn. Trợ lý có thể trả lời chậm; điều khiển thiết bị không bị ảnh hưởng.`,
    });
  }
  if (allowance !== null && allowance.enabled && quotaView(allowance).availableToday === 0) {
    const view = quotaView(allowance);
    const reset = `Ngày AI đặt lại lúc ${resetLabelVN(view.resetsAt, Date.now())}`;
    // A spent shared buffer is not the caller's own spending: say which one ran out. The reset
    // restores the allowance, but a shared buffer may still be empty, so no immediate promise is made.
    const text =
      view.personalRemaining === 0
        ? `Lượt riêng của bạn đã hết trong ngày AI này. ${reset}.`
        : `Quỹ dùng chung đã hết trong ngày AI này, nên chưa gửi được yêu cầu mới. ${reset}; sau mốc đó quỹ có thể vẫn đã hết.`;
    warnings.push({ tone: "warning", text });
  }
  return warnings;
}

export function AssistantOverview({ allowance, summary }: { allowance: AllowanceState; summary: GovernanceSummary | null }) {
  const data = allowance.status === "ready" ? allowance.data : null;
  const succeeded = summary?.stored_plan_outcomes.find((row) => row.status === "succeeded")?.count ?? 0;
  const warnings = overviewWarnings(data, summary);
  return (
    <section className="card assistant-overview" aria-labelledby="assistant-overview-title">
      <h2 id="assistant-overview-title" className="visually-hidden">Tổng quan trợ lý AI</h2>
      <div className="assistant-overview__status">
        {allowance.status === "error" ? (
          <p className="muted small" role="alert">{allowance.message}</p>
        ) : (
          <>
            <p className="assistant-overview__state">Trợ lý đã sẵn sàng</p>
            {data === null ? (
              <p className="muted small">Đang tải hạn mức…</p>
            ) : (
              <>
                <p className={data.enabled ? "assistant-overview__ai" : "assistant-overview__ai assistant-overview__ai--off"}>
                  {data.enabled ? "AI nâng cao đang bật" : "AI nâng cao chưa bật"}
                </p>
                {data.enabled ? (
                  <p className="assistant-overview__allowance">{quotaSummaryLine(data)}</p>
                ) : null}
              </>
            )}
          </>
        )}
      </div>

      {summary !== null ? (
        <dl className="assistant-overview__stats">
          <div>
            <dt>Yêu cầu đã ghi nhận</dt>
            <dd className="num">{formatCount(summary.total)}</dd>
          </div>
          <div>
            <dt>Kế hoạch đã chạy xong</dt>
            <dd className="num">
              {formatCount(succeeded)}
              <span className="muted small"> / {formatCount(summary.stored_plan_count)} đã lưu</span>
            </dd>
          </div>
        </dl>
      ) : null}

      {warnings.map((warning) => (
        <p key={warning.text} className={`assistant-overview__note assistant-overview__note--${warning.tone}`} role={warning.tone === "warning" ? "alert" : "status"}>
          {warning.text}
        </p>
      ))}
    </section>
  );
}
