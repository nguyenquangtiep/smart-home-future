import { useState } from "react";
import { X } from "lucide-react";
import type { CapabilityKind, CapabilityView, CommandValue, DeviceView } from "../api/types";
import { ApiError } from "../api/client";
import { useHome } from "../home/HomeProvider";
import { COMMAND_STATUS_LABEL, CAPABILITY_LABEL, reasonText } from "../home/labels";
import { HVAC_OPTIONS, TARGET_TEMPERATURE_RANGE, capabilityText, isControllable } from "../home/deviceView";
import type { TrackedCommand } from "../home/commandTracking";
import { StatusBadge } from "./StatusBadge";
import { ConfirmDialog } from "./ConfirmDialog";

interface Props {
  device: DeviceView;
  onClose: () => void;
}

/** Newest command for this device and capability, if this browser or the stream reported one. */
function latestFor(commands: TrackedCommand[], deviceId: string, kind: CapabilityKind): TrackedCommand | undefined {
  return commands.find((c) => c.deviceId === deviceId && c.capability === kind);
}

export function DevicePanel({ device, onClose }: Props) {
  const { commands, submitCommand, connection } = useHome();
  const [message, setMessage] = useState<string | null>(null);
  const [pendingLock, setPendingLock] = useState<CommandValue | null>(null);

  const send = async (capability: CapabilityKind, value: CommandValue) => {
    setMessage(null);
    try {
      const record = await submitCommand(device, capability, value);
      if (record.status === "rejected") {
        const reasons = record.reasons.map((r) => reasonText(r.code, r.message)).join(" ");
        setMessage(reasons || "Lệnh không được phép.");
      } else {
        setMessage(`Đã gửi lệnh: ${COMMAND_STATUS_LABEL[record.status]}.`);
      }
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "Không gửi được lệnh. Hãy thử lại.");
    }
  };

  const requestLock = (value: CommandValue) => {
    // Unlocking is a security action: ask before sending, in addition to server policy.
    if (value === "unlocked") setPendingLock(value);
    else void send("lock", value);
  };

  return (
    <aside className="panel" aria-labelledby="panel-title">
      <header className="panel__header">
        <div>
          <h2 id="panel-title">{device.name}</h2>
          <p className="muted">
            {device.manufacturer} · {device.model}
          </p>
        </div>
        <button type="button" className="icon-button" onClick={onClose} aria-label="Đóng chi tiết thiết bị">
          <X size={18} aria-hidden="true" />
        </button>
      </header>

      {connection !== "live" && (
        <p className="panel__note" role="status">
          Số liệu có thể chưa mới: kết nối trực tiếp đang {connection === "offline" ? "gián đoạn" : "được thiết lập lại"}.
        </p>
      )}

      <ul className="capability-list">
        {device.capabilities.map((capability) => {
          const last = latestFor(commands, device.id, capability.kind);
          return (
            <li key={capability.kind} className="capability">
              <div className="capability__head">
                <span>{CAPABILITY_LABEL[capability.kind]}</span>
                <StatusBadge status={device.connectivity === "offline" ? "offline" : capability.status} />
              </div>
              <p className="capability__value" aria-live="polite">
                {capabilityText(capability)}
              </p>
              {isControllable(device, capability) && (
                <Control
                  capability={capability}
                  onSend={send}
                  onRequestLock={requestLock}
                />
              )}
              {last !== undefined && (
                <p className="capability__last">
                  Lệnh gần nhất: {COMMAND_STATUS_LABEL[last.status]}
                  {last.reasonCodes.length > 0 &&
                    ` — ${last.reasonCodes.map((code, index) => reasonText(code, last.reasonMessages[index])).join(" ")}`}
                </p>
              )}
            </li>
          );
        })}
      </ul>

      {message !== null && (
        <p className="panel__note" role="status">
          {message}
        </p>
      )}

      {pendingLock !== null && (
        <ConfirmDialog
          title="Mở khóa cửa?"
          body={`Thiết bị ${device.name} sẽ được mở khóa. Chỉ xác nhận khi bạn đang ở gần cửa và đồng ý.`}
          confirmLabel="Mở khóa"
          onCancel={() => setPendingLock(null)}
          onConfirm={() => {
            const value = pendingLock;
            setPendingLock(null);
            void send("lock", value);
          }}
        />
      )}
    </aside>
  );
}

interface ControlProps {
  capability: CapabilityView;
  onSend: (kind: CapabilityKind, value: CommandValue) => Promise<void>;
  onRequestLock: (value: CommandValue) => void;
}

function Control({ capability, onSend, onRequestLock }: ControlProps) {
  const [draft, setDraft] = useState<number | string>(() => {
    if (typeof capability.value === "number") return capability.value;
    if (typeof capability.value === "string") return capability.value;
    return capability.kind === "target_temperature" ? TARGET_TEMPERATURE_RANGE.min : 0;
  });

  switch (capability.kind) {
    case "on_off": {
      const on = capability.value === true;
      return (
        <div className="control-row">
          <button type="button" className="button" aria-pressed={on} onClick={() => void onSend("on_off", true)}>
            Bật
          </button>
          <button type="button" className="button" aria-pressed={!on} onClick={() => void onSend("on_off", false)}>
            Tắt
          </button>
        </div>
      );
    }
    case "brightness":
    case "position": {
      const max = 100;
      const min = capability.kind === "brightness" ? 1 : 0;
      return (
        <div className="control-row">
          <input
            type="range"
            min={min}
            max={max}
            step={1}
            value={Number(draft)}
            aria-label={`${CAPABILITY_LABEL[capability.kind]} (${min}–${max}%)`}
            onChange={(event) => setDraft(Number(event.target.value))}
          />
          <span className="control-row__figure">{Number(draft)}%</span>
          <button type="button" className="button" onClick={() => void onSend(capability.kind, Number(draft))}>
            Áp dụng
          </button>
        </div>
      );
    }
    case "target_temperature":
      return (
        <div className="control-row">
          <input
            type="number"
            min={TARGET_TEMPERATURE_RANGE.min}
            max={TARGET_TEMPERATURE_RANGE.max}
            step={TARGET_TEMPERATURE_RANGE.step}
            value={Number(draft)}
            aria-label="Nhiệt độ đặt (°C)"
            onChange={(event) => setDraft(Number(event.target.value))}
          />
          <button type="button" className="button" onClick={() => void onSend("target_temperature", Number(draft))}>
            Áp dụng
          </button>
        </div>
      );
    case "hvac_mode":
      return (
        <div className="control-row">
          <select aria-label="Chế độ điều hòa" value={String(draft)} onChange={(event) => setDraft(event.target.value)}>
            {HVAC_OPTIONS.map((mode) => (
              <option key={mode} value={mode}>
                {mode}
              </option>
            ))}
          </select>
          <button type="button" className="button" onClick={() => void onSend("hvac_mode", String(draft))}>
            Áp dụng
          </button>
        </div>
      );
    case "lock":
      return (
        <div className="control-row">
          <button type="button" className="button" onClick={() => onRequestLock("locked")}>
            Khóa
          </button>
          <button type="button" className="button button--danger" onClick={() => onRequestLock("unlocked")}>
            Mở khóa
          </button>
        </div>
      );
    default:
      return null;
  }
}
