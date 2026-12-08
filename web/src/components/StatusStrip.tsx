import { Activity, Cpu, Droplets, ShieldAlert, Thermometer, Users } from "lucide-react";
import type { ReactNode } from "react";
import type { CapabilityKind } from "../api/types";
import { useHome } from "../home/HomeProvider";
import { isTerminal } from "../home/commandTracking";
import { formatValue } from "../home/labels";

/** First reported value of a sensor kind across all devices, or null when nothing has reported. */
function reading(devices: ReturnType<typeof useHome>["devices"], kind: CapabilityKind): string | null {
  for (const device of devices) {
    const c = device.capabilities.find((x) => x.kind === kind && x.value !== null);
    if (c !== undefined) return formatValue(kind, c.value);
  }
  return null;
}

export function StatusStrip() {
  const { devices, commands, alerts } = useHome();
  const online = devices.filter((d) => d.connectivity === "online").length;
  const active = commands.filter((c) => !isTerminal(c)).length;
  const openAlerts = alerts.filter((a) => a.state === "active").length;
  return (
    <section className="status-strip" aria-label="Tình trạng nhà">
      <Tile icon={<Cpu size={18} aria-hidden="true" />} label="Trực tuyến" value={`${online}/${devices.length}`} />
      <Tile icon={<Thermometer size={18} aria-hidden="true" />} label="Nhiệt độ" value={reading(devices, "temperature") ?? "—"} />
      <Tile icon={<Droplets size={18} aria-hidden="true" />} label="Độ ẩm" value={reading(devices, "humidity") ?? "—"} />
      <Tile icon={<Users size={18} aria-hidden="true" />} label="Hiện diện" value={reading(devices, "occupancy") ?? "—"} />
      <Tile icon={<Activity size={18} aria-hidden="true" />} label="Lệnh đang xử lý" value={String(active)} />
      <Tile icon={<ShieldAlert size={18} aria-hidden="true" />} label="Cảnh báo" value={String(openAlerts)} />
    </section>
  );
}

function Tile({ icon, label, value }: { icon: ReactNode; label: string; value: string }) {
  return (
    <div className="status-tile">
      <span className="status-tile__icon">{icon}</span>
      <span className="status-tile__text">
        <span className="status-tile__label">{label}</span>
        <strong className="status-tile__value">{value}</strong>
      </span>
    </div>
  );
}
