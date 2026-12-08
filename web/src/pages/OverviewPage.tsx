import { Activity, Cpu, Gauge, ShieldAlert } from "lucide-react";
import { useHome } from "../home/HomeProvider";
import { isTerminal } from "../home/commandTracking";
import { CAPABILITY_LABEL } from "../home/labels";
import { capabilityText } from "../home/deviceView";

export function OverviewPage() {
  const { devices, alerts, commands, home } = useHome();
  const online = devices.filter((d) => d.connectivity === "online").length;
  const active = commands.filter((c) => !isTerminal(c)).length;
  const readings = devices.flatMap((device) =>
    device.capabilities
      .filter((c) => ["temperature", "humidity", "occupancy", "power"].includes(c.kind) && c.value !== null)
      .map((capability) => ({ device, capability })),
  );

  return (
    <div className="page">
      <section className="metrics" aria-label="Tóm tắt">
        <Metric icon={<Cpu size={20} aria-hidden="true" />} label="Thiết bị trực tuyến" value={`${online}/${devices.length}`} />
        <Metric icon={<Activity size={20} aria-hidden="true" />} label="Lệnh đang xử lý" value={String(active)} />
        <Metric icon={<ShieldAlert size={20} aria-hidden="true" />} label="Cảnh báo đang mở" value={String(alerts.filter((a) => a.state === "active").length)} />
        <Metric icon={<Gauge size={20} aria-hidden="true" />} label="Phòng" value={String(home.rooms.length)} />
      </section>

      <section className="card" aria-labelledby="readings-title">
        <h2 id="readings-title">Chỉ số đo được</h2>
        {readings.length === 0 ? (
          <p className="muted">Chưa có số liệu cảm biến.</p>
        ) : (
          <ul className="readings">
            {readings.map(({ device, capability }) => (
              <li key={`${device.id}-${capability.kind}`}>
                <span className="muted">{device.name}</span>
                <strong>
                  {capability.kind === "occupancy"
                    ? capabilityText(capability)
                    : `${CAPABILITY_LABEL[capability.kind]}: ${capabilityText(capability)}`}
                </strong>
              </li>
            ))}
          </ul>
        )}
        <p className="muted small">
          Cảm biến chỉ đọc. "Chưa có số liệu" nghĩa là thiết bị chưa gửi báo cáo nào.
        </p>
      </section>
    </div>
  );
}

function Metric({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="metric">
      <span className="metric__icon">{icon}</span>
      <span className="metric__label">{label}</span>
      <strong className="metric__value">{value}</strong>
    </div>
  );
}
