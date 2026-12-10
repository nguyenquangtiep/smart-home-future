import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import type { CapabilityKind, CapabilityView, CommandRecord, CommandValue, DeviceView } from "../api/types";
import { ApiError } from "../api/client";
import { useHome } from "../home/HomeProvider";
import { COMMAND_STATUS_LABEL, CAPABILITY_LABEL, formatValue, reasonText } from "../home/labels";
import { HVAC_OPTIONS, TARGET_TEMPERATURE_RANGE, capabilityText, isControllable } from "../home/deviceView";
import { latestCommandFor } from "../home/commandTracking";
import { StatusBadge } from "./StatusBadge";
import { ConfirmDialog } from "./ConfirmDialog";

interface Props {
  device: DeviceView;
  roomName: string;
  onClose: () => void;
}

/**
 * Detail and controls for one device. On desktop it is a fixed panel at the right edge; on phones
 * a bottom sheet with its own scrolling. Either way the page behind keeps its scroll position.
 */
export function DeviceDrawer({ device, roomName, onClose }: Props) {
  const { commands, submitCommand, confirmCommand, connection, role } = useHome();
  const [message, setMessage] = useState<string | null>(null);
  const [pendingLock, setPendingLock] = useState<CommandValue | null>(null);
  // A sensitive command of the owner, waiting for their own explicit confirmation.
  const [selfConfirm, setSelfConfirm] = useState<CommandRecord | null>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    titleRef.current?.focus({ preventScroll: true });
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const send = async (capability: CapabilityKind, value: CommandValue) => {
    setMessage(null);
    try {
      const record = await submitCommand(device, capability, value);
      if (record.status === "rejected") {
        const reasons = record.reasons.map((r) => reasonText(r.code, r.message)).join(" ");
        setMessage(reasons || "Lệnh không được phép.");
      } else if (record.status === "awaiting_confirmation") {
        // The policy asks for an owner's confirmation. An owner gives it here, explicitly; a
        // member's request goes to the owner's approval centre. Nothing has been sent yet.
        if (role === "owner") setSelfConfirm(record);
        else setMessage("Đã gửi yêu cầu tới chủ nhà. Lệnh chỉ được thực hiện sau khi chủ nhà phê duyệt.");
      }
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "Không gửi được lệnh. Hãy thử lại.");
    }
  };

  const decideSelf = async (record: CommandRecord, approve: boolean) => {
    setSelfConfirm(null);
    try {
      const result = await confirmCommand(record.id, approve);
      setMessage(approve ? `Đã xác nhận. Lệnh: ${COMMAND_STATUS_LABEL[result.status].toLowerCase()}.` : "Đã hủy thao tác; lệnh không được gửi.");
    } catch (error) {
      // Never retried automatically: the confirmation may or may not have been recorded.
      setMessage(
        error instanceof ApiError
          ? error.message
          : "Chưa rõ kết quả vì mất kết nối. Kiểm tra mục Phê duyệt hoặc Lịch sử trước khi thử lại.",
      );
    }
  };

  const requestLock = (value: CommandValue) => {
    // Unlocking is a security action. A member is asked before the request goes to the owner;
    // an owner gets the self-confirmation dialog once the server says confirmation is needed.
    if (value === "unlocked" && role !== "owner") setPendingLock(value);
    else void send("lock", value);
  };

  const offline = device.connectivity === "offline";

  return (
    <div className="drawer-layer">
      <button type="button" className="drawer-scrim" aria-label="Đóng chi tiết" tabIndex={-1} onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="false" aria-labelledby="drawer-title">
        <div className="drawer__grip" aria-hidden="true" />
        <header className="drawer__header">
          <div className="drawer__heading">
            <p className="drawer__eyebrow">{roomName}</p>
            <h2 id="drawer-title" ref={titleRef} tabIndex={-1}>{device.name}</h2>
          </div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="Đóng chi tiết thiết bị">
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className="drawer__body">
          {connection !== "live" && (
            <p className="panel__note" role="status">
              Số liệu có thể chưa mới: kết nối trực tiếp đang {connection === "offline" ? "gián đoạn" : "được thiết lập lại"}.
            </p>
          )}
          {role === "guest" && <p className="panel__note">Vai trò khách chỉ xem trạng thái thiết bị.</p>}

          <ul className="capability-list">
            {device.capabilities.map((capability) => {
              const last = latestCommandFor(commands, device.id, capability.kind);
              return (
                <li key={capability.kind} className="capability">
                  <div className="capability__head">
                    <span>{CAPABILITY_LABEL[capability.kind]}</span>
                    <StatusBadge status={offline ? "offline" : capability.status} />
                  </div>
                  <p className="capability__value" aria-live="polite">
                    {capabilityText(capability)}
                  </p>
                  {role !== "guest" && isControllable(device, capability) && (
                    <Control capability={capability} onSend={send} onRequestLock={requestLock} />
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

          <details className="drawer__advanced">
            <summary>Thông tin kỹ thuật</summary>
            <dl>
              <dt>Hãng</dt>
              <dd>{device.manufacturer}</dd>
              <dt>Mẫu</dt>
              <dd>{device.model}</dd>
              <dt>Nguồn dữ liệu</dt>
              <dd>{device.gateway === "simulator" ? "Bộ mô phỏng" : device.gateway}</dd>
              <dt>Mã thiết bị</dt>
              <dd>{device.id}</dd>
            </dl>
          </details>
        </div>

        {pendingLock !== null && (
          <ConfirmDialog
            title="Gửi yêu cầu mở khóa?"
            body={`Yêu cầu mở khóa ${device.name} sẽ được gửi tới chủ nhà. Cửa chỉ mở sau khi chủ nhà phê duyệt.`}
            confirmLabel="Gửi yêu cầu"
            onCancel={() => setPendingLock(null)}
            onConfirm={() => {
              const value = pendingLock;
              setPendingLock(null);
              void send("lock", value);
            }}
          />
        )}
        {selfConfirm !== null && (
          <ConfirmDialog
            title="Xác nhận thao tác nhạy cảm?"
            body={`${device.name}: ${CAPABILITY_LABEL[selfConfirm.capability]} → ${formatValue(selfConfirm.capability, selfConfirm.value)}. ${
              selfConfirm.reasons[0] ? reasonText(selfConfirm.reasons[0].code, selfConfirm.reasons[0].message) : ""
            } Bạn là chủ nhà nên có thể tự xác nhận; chỉ xác nhận khi bạn chắc chắn.`}
            confirmLabel="Xác nhận và thực hiện"
            cancelLabel="Hủy thao tác"
            onCancel={() => void decideSelf(selfConfirm, false)}
            onConfirm={() => void decideSelf(selfConfirm, true)}
          />
        )}
      </aside>
    </div>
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
      const min = capability.kind === "brightness" ? 1 : 0;
      return (
        <div className="control-row">
          <input
            type="range"
            min={min}
            max={100}
            step={1}
            value={Number(draft)}
            aria-label={`${CAPABILITY_LABEL[capability.kind]} (${min}–100%)`}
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
