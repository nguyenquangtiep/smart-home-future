import { Activity, Cpu, Gauge, ShieldAlert } from "lucide-react";
import { useHome } from "../home/HomeProvider";
import { isTerminal } from "../home/commandTracking";
import { roomName } from "../home/deviceView";
import { QuickControls } from "../components/QuickControls";
import { SENSOR_KINDS, SensorCard } from "../components/SensorCard";

export function OverviewPage() {
  const { devices, alerts, commands, home } = useHome();
  const online = devices.filter((d) => d.connectivity === "online").length;
  const active = commands.filter((c) => !isTerminal(c)).length;
  const openAlerts = alerts.filter((a) => a.state === "active").length;
  const controls = devices.flatMap((device) => {
    const capability = device.capabilities.find((c) => c.kind === "on_off");
    return capability === undefined ? [] : [{ device, capability }];
  });
  const sensors = devices.flatMap((device) =>
    device.capabilities
      .filter((c) => SENSOR_KINDS.has(c.kind) && c.value !== null)
      .map((capability) => ({ device, capability })),
  );

  return (
    <div className="page">
      <section className="hero" aria-labelledby="overview-title">
        <p className="eyebrow">Tổng quan nhà</p>
        <h1 id="overview-title">{home.name}</h1>
        <p className="muted">
          {online}/{devices.length} thiết bị trực tuyến · {home.rooms.length} phòng ·{" "}
          {openAlerts === 0 ? "không có cảnh báo" : `${openAlerts} cảnh báo đang mở`}
        </p>
      </section>

      <section className="metrics" aria-label="Tóm tắt">
        <Metric icon={<Cpu size={18} aria-hidden="true" />} label="Thiết bị trực tuyến" value={`${online}/${devices.length}`} />
        <Metric icon={<Activity size={18} aria-hidden="true" />} label="Lệnh đang xử lý" value={String(active)} />
        <Metric icon={<ShieldAlert size={18} aria-hidden="true" />} label="Cảnh báo đang mở" value={String(openAlerts)} />
        <Metric icon={<Gauge size={18} aria-hidden="true" />} label="Phòng" value={String(home.rooms.length)} />
      </section>

      <section className="card" aria-labelledby="quick-title">
        <div className="section-head">
          <h2 id="quick-title">Điều khiển nhanh</h2>
          <p className="muted small">Đèn và ổ cắm. Khóa cửa điều khiển trong chi tiết thiết bị.</p>
        </div>
        <QuickControls controls={controls} />
      </section>

      <section className="card" aria-labelledby="readings-title">
        <div className="section-head">
          <h2 id="readings-title">Cảm biến</h2>
          <p className="muted small">Chỉ đọc. "Chưa có số liệu" nghĩa là thiết bị chưa gửi báo cáo nào.</p>
        </div>
        {sensors.length === 0 ? (
          <p className="muted">Chưa có số liệu cảm biến.</p>
        ) : (
          <div className="sensor-grid">
            {sensors.map(({ device, capability }) => (
              <SensorCard
                key={`${device.id}-${capability.kind}`}
                device={device}
                capability={capability}
                roomName={roomName(home.rooms, device.room_id)}
              />
            ))}
          </div>
        )}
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
