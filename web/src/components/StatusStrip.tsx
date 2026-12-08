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

interface Tile {
  key: string;
  label: string;
  value: string;
}

/**
 * Home readings as a row of figures: the number is the emphasis, the label sits above it small.
 * A reading that no device has reported is left out rather than shown as a dash.
 */
export function StatusStrip() {
  const { devices, commands, alerts } = useHome();
  const online = devices.filter((d) => d.connectivity === "online").length;
  const active = commands.filter((c) => !isTerminal(c)).length;
  const temperature = reading(devices, "temperature");
  const humidity = reading(devices, "humidity");
  const occupancy = reading(devices, "occupancy");
  const tiles: Tile[] = [
    ...(temperature !== null ? [{ key: "temperature", label: "Nhiệt độ", value: temperature }] : []),
    ...(humidity !== null ? [{ key: "humidity", label: "Độ ẩm", value: humidity }] : []),
    ...(occupancy !== null ? [{ key: "occupancy", label: "Hiện diện", value: occupancy }] : []),
    { key: "online", label: "Trực tuyến", value: `${online}/${devices.length}` },
  ];
  const openAlerts = alerts.filter((a) => a.state === "active").length;
  return (
    <section className="summary" aria-label="Tình trạng nhà">
      <ul className="env-tiles">
        {tiles.map((tile) => (
          <li key={tile.key} className="env-tile">
            <span className="env-tile__label">{tile.label}</span>
            <span className="env-tile__value">{tile.value}</span>
          </li>
        ))}
      </ul>
      <div className="summary__meta">
        {active > 0 && <span className="summary__pending">{active} lệnh đang xử lý</span>}
        {openAlerts > 0 && <span className="summary__alert">{openAlerts} cảnh báo đang mở</span>}
      </div>
    </section>
  );
}
