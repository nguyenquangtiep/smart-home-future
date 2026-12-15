import { useEffect, useState } from "react";
import { ApiError, apiRequest } from "../api/client";
import type { PoolQuota, QuotaAllowance, QuotaSummary } from "../api/types";
import { NO_DATA, dateTimeLabel, formatCount, formatPercent } from "./format";

export const POOL_LABEL: Record<PoolQuota["pool"], string> = {
  private: "Tài khoản riêng",
  demo: "Phiên dùng thử công khai",
};

export const DENIED_SCOPE_LABEL: Record<string, string> = {
  global_day: "Hết ngân sách ngày của hệ thống",
  global_minute: "Quá giới hạn phút của hệ thống",
  pool_day: "Hết ngân sách ngày của nhóm",
  visitor_day: "Khách dùng thử hết lượt ngày",
  visitor_minute: "Khách dùng thử quá giới hạn phút",
  network_day: "Một mạng hết lượt ngày",
  network_minute: "Một mạng quá giới hạn phút",
  concurrency: "Đang có yêu cầu chạy dở",
  tokens_minute: "Hết hạn mức token của phút",
};

export type QuotaState = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: QuotaSummary };

function Meter({ label, allowance }: { label: string; allowance: QuotaAllowance }) {
  const share = allowance.limit === 0 ? 1 : Math.min(allowance.used / allowance.limit, 1);
  return (
    <div className="quota-meter">
      <div className="quota-meter__row">
        <span>{label}</span>
        <span className="num">
          còn <strong>{formatCount(allowance.remaining)}</strong> / {formatCount(allowance.limit)}
        </span>
      </div>
      <div
        className="quota-meter__track"
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={allowance.limit}
        aria-valuenow={allowance.used}
      >
        <span className="quota-meter__fill" style={{ width: `${Math.round(share * 100)}%` }} />
      </div>
    </div>
  );
}

/** Loads today's AI quota once for every consumer on the governance page. */
export function useQuotaSummary(homeId: string, reloadKey: number): QuotaState {
  const [state, setState] = useState<QuotaState>({ status: "loading" });
  useEffect(() => {
    const controller = new AbortController();
    setState({ status: "loading" });
    apiRequest<QuotaSummary>(`/api/v1/homes/${homeId}/ai-quota/summary`, { signal: controller.signal })
      .then((data) => setState({ status: "ready", data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const unavailable = error instanceof ApiError && error.status === 503;
        setState({
          status: "error",
          message: unavailable ? "Không đọc được sổ hạn mức AI." : "Không tải được hạn mức AI. Hãy thử lại.",
        });
      });
    return () => controller.abort();
  }, [homeId, reloadKey]);
  return state;
}

/** Today's AI quota: budgets, usage per pool, refusals and reported tokens. Owners only; a demo
 *  owner receives only the demo pool from the server, never private usage. */
export function QuotaPanel({ state }: { state: QuotaState }) {
  return (
    <section className="card gov-panel" aria-labelledby="quota-title">
      <header className="gov-panel__head">
        <h2 id="quota-title">Hạn mức AI của ngày AI hiện tại</h2>
        <p className="muted small">
          Mỗi lần gọi nhà cung cấp được giữ chỗ trước khi gửi, kể cả lần gọi lỗi. Ngày AI do máy chủ xác định theo múi
          giờ cấu hình của hạn mức, và mốc đặt lại được hiển thị theo giờ Việt Nam. Số liệu đọc từ sổ hạn mức, không
          phải từ nhà cung cấp.
        </p>
      </header>
      {state.status === "loading" ? <p className="muted small">Đang tải hạn mức…</p> : null}
      {state.status === "error" ? (
        <p className="page-note page-note--error" role="alert">
          {state.message}
        </p>
      ) : null}
      {state.status === "ready" ? <QuotaBody data={state.data} /> : null}
    </section>
  );
}

export function QuotaBody({ data }: { data: QuotaSummary }) {
  const limits = data.limits;
  return (
    <div className="quota">
      <p className={data.enabled ? "plan-tone plan-tone--success" : "plan-tone plan-tone--neutral"} role="status">
        {data.enabled ? "AI nâng cao đang bật" : "AI nâng cao chưa bật: không có lần gọi nào được gửi"}
      </p>
      <p className="muted small">
        Ngày {data.day} · đặt lại lúc {dateTimeLabel(data.resets_at)}
        {data.visibility === "demo" ? " · Bạn đang xem phần dùng thử công khai; số liệu tài khoản riêng được ẩn." : ""}
      </p>
      {data.system !== null ? (
        <div className="quota-meters" aria-label="Ngân sách hệ thống">
          <Meter label="Lượt gọi trong ngày AI (toàn hệ thống)" allowance={data.system.daily} />
          <Meter label="Lượt gọi trong 60 giây gần nhất" allowance={data.system.minute} />
          <Meter label="Token trong 60 giây gần nhất" allowance={data.system.tokens_minute} />
        </div>
      ) : null}
      <div className="table-wrap">
        <table className="table gov-table">
          <thead>
            <tr>
              <th scope="col">Nhóm</th>
              <th scope="col" className="num">Đã gọi</th>
              <th scope="col" className="num">Còn lại</th>
              <th scope="col" className="num">Bị từ chối</th>
              <th scope="col" className="num">Token báo cáo (vào/ra)</th>
              <th scope="col" className="num">Độ phủ token</th>
            </tr>
          </thead>
          <tbody>
            {data.pools.map((pool) => (
              <tr key={pool.pool}>
                <td>{POOL_LABEL[pool.pool]}</td>
                <td className="num">
                  {formatCount(pool.daily.used)} / {formatCount(pool.daily.limit)}
                </td>
                <td className="num">{formatCount(pool.daily.remaining)}</td>
                <td className="num">{formatCount(pool.denied)}</td>
                <td className="num">
                  {formatCount(pool.reported_input_tokens)} / {formatCount(pool.reported_output_tokens)}
                </td>
                <td className="num">
                  {pool.token_reporting_coverage === null ? NO_DATA : formatPercent(pool.token_reporting_coverage)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted small">
        Lần gọi nhà cung cấp trong ngày AI: {formatCount(data.provider_attempts)}. Token ước tính đã giữ chỗ:{" "}
        {formatCount(data.pools.reduce((sum, pool) => sum + pool.estimated_tokens, 0))} (chỉ để chặn trước; không phải
        số Google báo cáo).
      </p>
      {data.denied.length > 0 ? (
        <ul className="quota-denied" aria-label="Yêu cầu bị từ chối theo giới hạn">
          {data.denied.map((item) => (
            <li key={`${item.pool}-${item.scope}`}>
              {POOL_LABEL[item.pool]}: {DENIED_SCOPE_LABEL[item.scope] ?? item.scope} ×{formatCount(item.count)}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted small">Hôm nay chưa có yêu cầu nào bị từ chối vì hạn mức.</p>
      )}
      <details className="quota-limits">
        <summary>Giới hạn đang cấu hình</summary>
        <dl className="gov-facts">
          <div>
            <dt>Google (dự án dùng chung)</dt>
            <dd>
              {formatCount(limits.provider_daily)}/ngày · {formatCount(limits.provider_per_minute)}/phút ·{" "}
              {formatCount(limits.provider_tokens_per_minute)} token/phút
            </dd>
          </div>
          <div>
            <dt>Ứng dụng</dt>
            <dd>
              {formatCount(limits.global_daily)}/ngày · {formatCount(limits.global_per_minute)}/phút · để dành{" "}
              {formatCount(limits.reserved_daily)}/ngày ngoài ứng dụng
            </dd>
          </div>
          <div>
            <dt>Theo nhóm</dt>
            <dd>
              Riêng {formatCount(limits.private_daily)}/ngày · dùng thử {formatCount(limits.demo_daily)}/ngày
            </dd>
          </div>
          <div>
            <dt>Mỗi khách dùng thử</dt>
            <dd>
              {formatCount(limits.visitor_daily)}/ngày · {formatCount(limits.visitor_per_minute)}/phút ·{" "}
              {formatCount(limits.concurrency)} yêu cầu cùng lúc
            </dd>
          </div>
          <div>
            <dt>Token và kích thước</dt>
            <dd>
              {formatCount(limits.tokens_per_minute)} token ước tính/phút · tối đa {formatCount(limits.max_prompt_chars)} ký
              tự mỗi yêu cầu
            </dd>
          </div>
        </dl>
      </details>
    </div>
  );
}
