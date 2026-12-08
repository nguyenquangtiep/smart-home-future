import { useState } from "react";
import { Power } from "lucide-react";
import type { CapabilityView, CommandValue, DeviceView } from "../api/types";
import { ApiError } from "../api/client";
import { useHome } from "../home/HomeProvider";
import { COMMAND_STATUS_LABEL, reasonText } from "../home/labels";
import { isControllable } from "../home/deviceView";
import { latestCommandFor } from "../home/commandTracking";

interface Control {
  device: DeviceView;
  capability: CapabilityView;
}

/** Only on/off devices (lights, plugs) get one-tap controls. Locks and other devices stay in
 *  their detail panel, where unlocking asks for confirmation first. */
export function QuickControls({ controls }: { controls: Control[] }) {
  const { submitCommand, commands, role } = useHome();
  const canControl = role !== "guest";
  const [message, setMessage] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const toggle = async ({ device, capability }: Control) => {
    const next: CommandValue = capability.value !== true;
    setMessage(null);
    setBusyId(device.id);
    try {
      const record = await submitCommand(device, "on_off", next);
      if (record.status === "rejected") {
        setMessage(`${device.name}: ${record.reasons.map((r) => reasonText(r.code, r.message)).join(" ") || "Lệnh không được phép."}`);
      } else {
        setMessage(`${device.name}: ${COMMAND_STATUS_LABEL[record.status]}.`);
      }
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : `${device.name}: không gửi được lệnh. Hãy thử lại.`);
    } finally {
      setBusyId(null);
    }
  };

  if (controls.length === 0) {
    return <p className="muted">Chưa có đèn hoặc ổ cắm nào để điều khiển nhanh.</p>;
  }

  return (
    <>
      {!canControl && <p className="muted small">Vai trò khách chỉ xem trạng thái. Chủ nhà hoặc thành viên điều khiển thiết bị.</p>}
      <ul className="quick-grid">
        {controls.map((control) => {
          const { device, capability } = control;
          const on = capability.value === true;
          const offline = device.connectivity === "offline";
          const pending = capability.status === "pending";
          const last = latestCommandFor(commands, device.id, "on_off");
          const disabled = !canControl || !isControllable(device, capability) || pending || busyId !== null;
          return (
            <li key={device.id}>
              <button
                type="button"
                className={`quick${on ? " quick--on" : ""}`}
                aria-pressed={on}
                disabled={disabled}
                onClick={() => void toggle(control)}
              >
                <span className="quick__icon">
                  <Power size={20} aria-hidden="true" />
                </span>
                <span className="quick__name">{device.name}</span>
                <span className="quick__state">
                  {offline ? "Mất kết nối" : pending ? "Đang chờ xác nhận" : on ? "Đang bật" : "Đang tắt"}
                </span>
                {last !== undefined && <span className="quick__last muted small">{COMMAND_STATUS_LABEL[last.status]}</span>}
              </button>
            </li>
          );
        })}
      </ul>
      {message !== null && (
        <p className="page-note" role="status" aria-live="polite">
          {message}
        </p>
      )}
    </>
  );
}
