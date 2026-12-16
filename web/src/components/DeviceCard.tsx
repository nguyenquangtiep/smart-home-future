import { useEffect, useState } from "react";
import { Blinds, Droplets, Flame, Lightbulb, Lock, Snowflake, Star, Thermometer, Tv, Users, Zap, type LucideIcon } from "lucide-react";
import type { DeviceView } from "../api/types";
import { ApiError } from "../api/client";
import { useHome } from "../home/HomeProvider";
import { primaryCapability, readingStatus, readingText } from "../home/deviceView";
import { quickToggleCapability } from "../home/quickControl";
import { COMMAND_STATUS_LABEL, reasonText } from "../home/labels";
import { StatusBadge } from "./StatusBadge";

const TYPE_ICON: Record<string, LucideIcon> = {
  light: Lightbulb,
  tv: Tv,
  air_conditioner: Snowflake,
  lock: Lock,
  curtain: Blinds,
  water_heater: Flame,
};

const SENSOR_ICON: Partial<Record<string, LucideIcon>> = {
  temperature: Thermometer,
  humidity: Droplets,
  occupancy: Users,
  power: Zap,
};

/**
 * Name words that say a sensor detects presence. Used only for identity: a guest's device has no reading, so its
 * approved name is the only metadata that tells the kind. The icon never reveals whether anyone is present.
 */
const PRESENCE_NAME = /hiện diện|chuyển động|occupancy|presence|motion/i;

/**
 * Icon from the device type; sensors use the kind of their main reading. A sensor without a visible reading (a
 * guest's view) falls back to its approved name, so a presence sensor keeps the presence icon.
 */
export function deviceIcon(device: DeviceView): LucideIcon {
  if (device.type !== "sensor") return TYPE_ICON[device.type] ?? Zap;
  const capability = primaryCapability(device);
  if (capability !== undefined) return SENSOR_ICON[capability.kind] ?? Thermometer;
  return PRESENCE_NAME.test(device.name) ? Users : Thermometer;
}

interface Props {
  device: DeviceView;
  roomName: string;
  selected?: boolean;
  /** Present on the dashboard, where the person pins devices. */
  favorite?: boolean;
  /** False under a room heading, where the room name would only repeat. */
  showRoom?: boolean;
  onOpen: (deviceId: string) => void;
  onToggleFavorite?: (deviceId: string) => void;
}

/** One device: reading, status, detail button and, where allowed, a one-tap switch. */
export function DeviceCard({
  device,
  roomName,
  selected = false,
  favorite,
  showRoom = true,
  onOpen,
  onToggleFavorite,
}: Props) {
  const { role, submitCommand } = useHome();
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const status = readingStatus(device);
  const offline = device.connectivity === "offline";
  const toggle = quickToggleCapability(device, role);
  const on = toggle?.value === true;
  const Icon = deviceIcon(device);

  // The note describes the last command; once the device state changes it is stale, so drop it.
  useEffect(() => {
    setNote(null);
  }, [on]);

  const flip = async () => {
    if (toggle === undefined) return;
    setBusy(true);
    setNote(null);
    try {
      const record = await submitCommand(device, "on_off", !on);
      setNote(
        record.status === "rejected"
          ? record.reasons.map((r) => reasonText(r.code, r.message)).join(" ") || "Lệnh không được phép."
          : COMMAND_STATUS_LABEL[record.status],
      );
    } catch (error) {
      setNote(error instanceof ApiError ? error.message : "Không gửi được lệnh.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <article
      className={`device-card${selected ? " device-card--selected" : ""}${offline ? " device-card--offline" : ""}${on ? " device-card--on" : ""}`}
    >
      <button type="button" className="device-card__open" onClick={() => onOpen(device.id)} aria-label={`${device.name}, ${roomName}. Mở chi tiết`}>
        <span className="device-card__icon" aria-hidden="true">
          <Icon size={20} />
        </span>
        <span className="device-card__text">
          <span className="device-card__name">{device.name}</span>
          <span className="device-card__value">{readingText(device)}</span>
          {showRoom && <span className="device-card__room">{roomName}</span>}
        </span>
      </button>
      <div className="device-card__footer">
        {status !== null && <StatusBadge status={status} />}
        {onToggleFavorite !== undefined && (
          <button
            type="button"
            className={`icon-button device-card__pin${favorite ? " device-card__pin--on" : ""}`}
            aria-pressed={favorite === true}
            aria-label={favorite ? `Bỏ ghim ${device.name}` : `Ghim ${device.name} lên tổng quan`}
            onClick={() => onToggleFavorite(device.id)}
          >
            <Star size={16} aria-hidden="true" fill={favorite ? "currentColor" : "none"} />
          </button>
        )}
        {toggle !== undefined && (
          <button
            type="button"
            role="switch"
            className="switch"
            aria-checked={on}
            aria-label={`${device.name}: ${on ? "đang bật" : "đang tắt"}`}
            disabled={busy}
            onClick={() => void flip()}
          >
            <span className="switch__knob" aria-hidden="true" />
          </button>
        )}
      </div>
      {note !== null && <p className="device-card__note" role="status">{note}</p>}
    </article>
  );
}
