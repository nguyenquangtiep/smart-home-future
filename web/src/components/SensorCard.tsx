import { Droplets, Thermometer, Users, Zap, type LucideIcon } from "lucide-react";
import type { CapabilityKind, CapabilityView, DeviceView } from "../api/types";
import { CAPABILITY_LABEL } from "../home/labels";
import { capabilityText } from "../home/deviceView";
import { StatusBadge } from "./StatusBadge";

export const SENSOR_KINDS: ReadonlySet<CapabilityKind> = new Set<CapabilityKind>([
  "temperature",
  "humidity",
  "occupancy",
  "power",
]);

/** Card titles that differ from the shared labels: the value already says "Có người". */
const SENSOR_LABEL: Partial<Record<CapabilityKind, string>> = { occupancy: "Hiện diện" };

const SENSOR_ICON: Partial<Record<CapabilityKind, LucideIcon>> = {
  temperature: Thermometer,
  humidity: Droplets,
  occupancy: Users,
  power: Zap,
};

interface Props {
  device: DeviceView;
  capability: CapabilityView;
  roomName: string;
}

/** Read-only sensor reading. Shows the backend value and status; never a guessed number. */
export function SensorCard({ device, capability, roomName }: Props) {
  const Icon = SENSOR_ICON[capability.kind] ?? Zap;
  const offline = device.connectivity === "offline";
  return (
    <article className="sensor-card">
      <header className="sensor-card__head">
        <span className="sensor-card__icon">
          <Icon size={20} aria-hidden="true" />
        </span>
        <StatusBadge status={offline ? "offline" : capability.status} />
      </header>
      <p className="sensor-card__label">{SENSOR_LABEL[capability.kind] ?? CAPABILITY_LABEL[capability.kind]}</p>
      <p className="sensor-card__value">{capabilityText(capability)}</p>
      <p className="sensor-card__meta muted small">
        {device.name} · {roomName}
      </p>
    </article>
  );
}
