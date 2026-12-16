import { AlertTriangle, ShieldAlert } from "lucide-react";
import type { AlertSummary } from "../api/types";
import { useHome } from "../home/HomeProvider";
import { COMMAND_STATUS_LABEL } from "../home/labels";

const ALERT_TEXT: Record<AlertSummary["code"], string> = {
  GATEWAY_OFFLINE: "Mất kết nối với cổng thiết bị",
  DEVICE_UNAVAILABLE: "Thiết bị không sẵn sàng",
  STATE_UNVERIFIABLE: "Không kiểm chứng được trạng thái thiết bị",
  COMMAND_UNVERIFIED: "Có lệnh chưa được xác minh",
  STORAGE_DEGRADED: "Lưu trữ lệnh đang suy giảm",
  ALERT_LIMIT: "Có nhiều cảnh báo hơn giới hạn hiển thị",
};

/** Critical alerts first. Pending confirmations always show here, above device cards. */
export function SafetyBanner({
  onOpenCommands,
  ownerView = false,
  hideAwaiting = false,
}: {
  /** Opens the page that lists the pending requests; absent when the role may not open one (a guest). */
  onOpenCommands?: () => void;
  ownerView?: boolean;
  /** True on the approval centre itself, which already lists the pending requests. */
  hideAwaiting?: boolean;
}) {
  const { alerts, commands } = useHome();
  const awaiting = hideAwaiting ? [] : commands.filter((c) => c.status === "awaiting_confirmation");
  const sorted = [...alerts].sort((a, b) => (a.severity === b.severity ? 0 : a.severity === "critical" ? -1 : 1));
  if (sorted.length === 0 && awaiting.length === 0) return null;

  return (
    <section className="safety" aria-live="assertive" aria-label="Cảnh báo an toàn">
      {sorted.map((alert) => (
        <p key={alert.id} className={`safety__item safety__item--${alert.severity}`}>
          <ShieldAlert size={18} aria-hidden="true" />
          <span>{ALERT_TEXT[alert.code]}</span>
        </p>
      ))}
      {awaiting.length > 0 && (
        <p className="safety__item safety__item--warning">
          <AlertTriangle size={18} aria-hidden="true" />
          <span>
            {ownerView
              ? `${awaiting.length} yêu cầu đang chờ bạn phê duyệt.`
              : `${awaiting.length} lệnh ${COMMAND_STATUS_LABEL.awaiting_confirmation.toLowerCase()}.`}
          </span>
          {onOpenCommands !== undefined && (
            <button type="button" className="link-button" onClick={onOpenCommands}>
              {ownerView ? "Mở Phê duyệt" : "Xem lệnh"}
            </button>
          )}
        </p>
      )}
    </section>
  );
}
