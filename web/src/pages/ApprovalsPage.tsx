import { useState } from "react";
import { CheckCircle2, Clock, RefreshCw, ShieldAlert } from "lucide-react";
import type { PendingApproval } from "../api/types";
import { ConfirmDialog } from "../components/ConfirmDialog";
import type { ApprovalsValue } from "../home/useApprovals";
import { CAPABILITY_LABEL, ROLE_LABEL, SAFETY_LABEL, formatValue, reasonText } from "../home/labels";

interface Props {
  approvals: ApprovalsValue;
  onOpenHistory: () => void;
}

function formatClock(iso: string): string {
  return new Date(iso).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
}

function minutesLeft(iso: string, nowMs: number): number {
  return Math.max(0, Math.ceil((Date.parse(iso) - nowMs) / 60_000));
}

/** Owner approval centre (V5.0.3): requests that wait for the owner's confirmation, in one place.
 *  Only actionable requests are shown; decided and expired ones stay in Lịch sử and the audit log. */
export function ApprovalsPage({ approvals, onOpenHistory }: Props) {
  const { state, actionable, deciding, notice, reload, decide } = approvals;
  const [pending, setPending] = useState<{ item: PendingApproval; approve: boolean } | null>(null);
  const now = Date.now();

  return (
    <div className="page approvals-page">
      <header className="page-head">
        <div>
          <h1 className="page-title">Phê duyệt</h1>
          <p className="page-sub">
            Thao tác nhạy cảm do thành viên yêu cầu chờ chủ nhà xác nhận tại đây. Lệnh chỉ được gửi sau khi bạn phê duyệt
            và hệ thống kiểm tra lại quyền, trạng thái thiết bị.
          </p>
        </div>
        <button type="button" className="button" onClick={reload} disabled={state.status === "loading"}>
          <RefreshCw size={16} aria-hidden="true" /> Tải lại
        </button>
      </header>

      {notice !== null && (
        <p className="page-note" role="status">
          {notice}
        </p>
      )}

      {state.status === "loading" && (
        <p className="page-note" role="status">
          Đang tải yêu cầu phê duyệt…
        </p>
      )}

      {state.status === "error" && (
        <div className="history-error" role="alert">
          <p>{state.message}</p>
          <button type="button" className="button" onClick={reload}>
            Thử lại
          </button>
        </div>
      )}

      {state.status === "ready" && (
        <p className="approvals__count" role="status" aria-live="polite">
          {actionable.length === 0 ? "Không có yêu cầu nào đang chờ." : `${actionable.length} yêu cầu đang chờ phê duyệt`}
        </p>
      )}

      {state.status === "ready" && actionable.length === 0 && (
        <section className="card approvals__empty">
          <CheckCircle2 size={28} aria-hidden="true" />
          <p>Mọi yêu cầu đã được xử lý.</p>
          <p className="small muted">
            Yêu cầu đã phê duyệt, bị từ chối hoặc hết hạn vẫn được lưu trong Lịch sử và nhật ký kiểm toán.
          </p>
          <button type="button" className="button button--quiet" onClick={onOpenHistory}>
            Mở Lịch sử
          </button>
        </section>
      )}

      {actionable.length > 0 && (
        <ul className="approvals__list" aria-label="Yêu cầu đang chờ phê duyệt">
          {actionable.map((item) => {
            const { command } = item;
            const busy = deciding.has(command.id);
            const reason = command.reasons[0];
            return (
              <li key={command.id} className="approval-card">
                <div className="approval-card__head">
                  <div>
                    <p className="approval-card__device">{item.device_name}</p>
                    <p className="small muted">{item.room_name ?? "Không rõ phòng"}</p>
                  </div>
                  {item.expires_at !== null && (
                    <span className="approval-card__expiry">
                      <Clock size={14} aria-hidden="true" /> Còn {minutesLeft(item.expires_at, now)} phút
                    </span>
                  )}
                </div>
                <dl className="approval-card__facts">
                  <dt>Người yêu cầu</dt>
                  <dd>
                    {item.requester_name}
                    {item.requester_role && ROLE_LABEL[item.requester_role] !== item.requester_name
                      ? ` (${ROLE_LABEL[item.requester_role]})`
                      : ""}
                  </dd>
                  <dt>Yêu cầu</dt>
                  <dd>
                    {CAPABILITY_LABEL[command.capability]} → <strong>{formatValue(command.capability, command.value)}</strong>
                  </dd>
                  <dt>Lý do cần xác nhận</dt>
                  <dd>{reason ? reasonText(reason.code, reason.message) : "Thao tác nhạy cảm"}</dd>
                  <dt>Rủi ro</dt>
                  <dd className="approval-card__risk">
                    <ShieldAlert size={14} aria-hidden="true" /> {item.safety ? SAFETY_LABEL[item.safety] : "Chưa rõ"}
                  </dd>
                  <dt>Thời điểm yêu cầu</dt>
                  <dd>{formatClock(command.created_at)}</dd>
                  {item.expires_at !== null && (
                    <>
                      <dt>Hết hạn</dt>
                      <dd>{formatClock(item.expires_at)}</dd>
                    </>
                  )}
                </dl>
                <div className="approval-card__actions">
                  <button
                    type="button"
                    className="button button--primary"
                    disabled={busy}
                    onClick={() => setPending({ item, approve: true })}
                  >
                    {busy ? "Đang xử lý…" : "Phê duyệt"}
                  </button>
                  <button type="button" className="button" disabled={busy} onClick={() => setPending({ item, approve: false })}>
                    Từ chối
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {pending !== null && (
        <ConfirmDialog
          title={pending.approve ? "Phê duyệt yêu cầu?" : "Từ chối yêu cầu?"}
          body={`${pending.item.requester_name} yêu cầu ${pending.item.device_name}: ${CAPABILITY_LABEL[pending.item.command.capability]} → ${formatValue(
            pending.item.command.capability,
            pending.item.command.value,
          )}.${pending.approve ? " Lệnh sẽ được gửi ngay sau khi kiểm tra lại." : " Lệnh sẽ không được gửi."}`}
          confirmLabel={pending.approve ? "Phê duyệt" : "Từ chối"}
          onCancel={() => setPending(null)}
          onConfirm={() => {
            const target = pending;
            setPending(null);
            void decide(target.item, target.approve);
          }}
        />
      )}
    </div>
  );
}
