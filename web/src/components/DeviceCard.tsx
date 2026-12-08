import { WifiOff } from "lucide-react";
import type { DeviceView } from "../api/types";
import { CAPABILITY_LABEL } from "../home/labels";
import { capabilityText, primaryCapability } from "../home/deviceView";
import { StatusBadge } from "./StatusBadge";

interface Props {
  device: DeviceView;
  selected: boolean;
  onSelect: (deviceId: string) => void;
}

export function DeviceCard({ device, selected, onSelect }: Props) {
  const main = primaryCapability(device);
  const offline = device.connectivity === "offline";
  return (
    <button
      type="button"
      className={`device-card${selected ? " device-card--selected" : ""}${offline ? " device-card--offline" : ""}`}
      aria-pressed={selected}
      onClick={() => onSelect(device.id)}
    >
      <span className="device-card__name">
        {offline && <WifiOff size={16} aria-hidden="true" />}
        {device.name}
      </span>
      <span className="device-card__type">{device.model}</span>
      {main !== undefined ? (
        <>
          <span className="device-card__value">{capabilityText(main)}</span>
          <span className="device-card__meta">
            {CAPABILITY_LABEL[main.kind]} · <StatusBadge status={offline ? "offline" : main.status} />
          </span>
        </>
      ) : (
        <span className="device-card__value">Chưa có số liệu</span>
      )}
    </button>
  );
}
