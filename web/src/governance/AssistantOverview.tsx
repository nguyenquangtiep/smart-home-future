import type { GovernanceSummary, PoolQuota, QuotaSummary } from "../api/types";
import { dateTimeLabel, formatCount } from "./format";
import type { QuotaState } from "./QuotaPanel";

export interface OverviewWarning {
  tone: "warning" | "info";
  text: string;
}

/** The pool the caller spends from: a demo visitor sees only the demo pool. */
export function personalPool(data: QuotaSummary): PoolQuota | undefined {
  const pool = data.visibility === "demo" ? "demo" : "private";
  return data.pools.find((entry) => entry.pool === pool);
}

/**
 * Actionable warnings for the everyday view. A provider failure is a fault to report; an AI that is
 * switched off on purpose is information, never an error.
 */
export function overviewWarnings(data: QuotaSummary | null, summary: GovernanceSummary | null): OverviewWarning[] {
  const warnings: OverviewWarning[] = [];
  if (data !== null && !data.enabled) {
    warnings.push({ tone: "info", text: "AI đang tắt có chủ đích, nên không có lần gọi nào được gửi tới nhà cung cấp. Điều khiển thiết bị vẫn dùng bình thường." });
  }
  if (summary !== null && summary.provider_failure_count > 0) {
    warnings.push({
      tone: "warning",
      text: `Nhà cung cấp AI lỗi ${formatCount(summary.provider_failure_count)} lần trong khoảng đã chọn. Trợ lý có thể trả lời chậm; điều khiển thiết bị không bị ảnh hưởng.`,
    });
  }
  const remaining = data === null ? null : personalPool(data)?.daily.remaining ?? null;
  if (data !== null && data.enabled && remaining === 0) {
    warnings.push({ tone: "warning", text: `Đã hết lượt AI hôm nay. Lượt mới đến lúc ${dateTimeLabel(data.resets_at)}.` });
  }
  return warnings;
}

export function AssistantOverview({ quota, summary }: { quota: QuotaState; summary: GovernanceSummary | null }) {
  const data = quota.status === "ready" ? quota.data : null;
  const pool = data === null ? undefined : personalPool(data);
  const succeeded = summary?.stored_plan_outcomes.find((row) => row.status === "succeeded")?.count ?? 0;
  const warnings = overviewWarnings(data, summary);
  return (
    <section className="card assistant-overview" aria-labelledby="assistant-overview-title">
      <h2 id="assistant-overview-title" className="visually-hidden">Tổng quan trợ lý AI</h2>
      <div className="assistant-overview__status">
        {data === null ? (
          <p className="muted small">{quota.status === "error" ? quota.message : "Đang tải hạn mức…"}</p>
        ) : (
          <>
            <p className={data.enabled ? "assistant-overview__state" : "assistant-overview__state assistant-overview__state--off"}>
              {data.enabled ? "Trợ lý đang bật" : "Trợ lý đang tắt"}
            </p>
            {pool !== undefined ? (
              <p className="assistant-overview__allowance">
                Còn <strong className="num">{formatCount(pool.daily.remaining)}</strong> / {formatCount(pool.daily.limit)} lượt hôm nay
              </p>
            ) : null}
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
