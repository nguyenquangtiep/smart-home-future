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

/** One compact line of home facts. Warnings are shown separately, and only when they exist. */
export function StatusStrip() {
  const { devices, commands, alerts } = useHome();
  const online = devices.filter((d) => d.connectivity === "online").length;
  const active = commands.filter((c) => !isTerminal(c)).length;
  const facts = [
    `${online}/${devices.length} thiết bị trực tuyến`,
    reading(devices, "temperature") !== null ? `Nhiệt độ ${reading(devices, "temperature")}` : null,
    reading(devices, "humidity") !== null ? `Độ ẩm ${reading(devices, "humidity")}` : null,
    reading(devices, "occupancy") !== null ? reading(devices, "occupancy") : null,
    active > 0 ? `${active} lệnh đang xử lý` : null,
  ].filter((fact): fact is string => fact !== null);
  const openAlerts = alerts.filter((a) => a.state === "active").length;
  return (
    <section className="summary" aria-label="Tình trạng nhà">
      <p className="summary__facts">
        {facts.map((fact, index) => (
          <span key={fact}>
            {index > 0 && <span className="summary__sep" aria-hidden="true">·</span>}
            {fact}
          </span>
        ))}
      </p>
      {openAlerts > 0 && <span className="summary__alert">{openAlerts} cảnh báo đang mở</span>}
    </section>
  );
}
