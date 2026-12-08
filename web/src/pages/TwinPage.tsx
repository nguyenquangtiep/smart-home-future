import { useState } from "react";
import { DeviceCard } from "../components/DeviceCard";
import { DevicePanel } from "../components/DevicePanel";
import { HouseScene } from "../twin/HouseScene";
import { useHome } from "../home/HomeProvider";

/** WebGL is optional: without it the same devices stay reachable as a list (VISUAL_DESIGN_STANDARD §4.3). */
function hasWebGL(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

export function TwinPage() {
  const { home, devices } = useHome();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showList, setShowList] = useState(false);
  const selected = devices.find((d) => d.id === selectedId) ?? null;
  const webgl = hasWebGL();
  const use3D = webgl && !showList;

  return (
    <div className="page page--split">
      <div className="card twin">
        <div className="twin__toolbar">
          <h2>Mô hình 3D</h2>
          <button type="button" className="button" onClick={() => setShowList((v) => !v)}>
            {use3D ? "Xem danh sách" : "Xem mô hình 3D"}
          </button>
        </div>
        {use3D ? (
          <div className="twin__canvas" role="region" aria-label="Mô hình 3D nhà. Chọn thiết bị trong danh sách bên dưới nếu không dùng được chuột.">
            <HouseScene home={home} devices={devices} selectedId={selectedId} onSelect={setSelectedId} />
          </div>
        ) : (
          <p className="muted small">{webgl ? "Đang hiển thị danh sách thiết bị." : "Trình duyệt không hỗ trợ WebGL. Hiển thị danh sách thiết bị."}</p>
        )}
        <div className="twin__legend small muted">
          Màu điểm: xanh lá đã xác nhận · tím giả lập · cam đang chờ · xám cũ/chưa rõ · đỏ mất kết nối. Mô hình chỉ để hiển thị vị trí; không dùng để điều khiển.
        </div>
        <h3 className="twin__list-title">Thiết bị</h3>
        <div className="device-grid">
          {devices.map((device) => (
            <DeviceCard key={device.id} device={device} selected={device.id === selectedId} onSelect={setSelectedId} />
          ))}
        </div>
      </div>
      {selected !== null && <DevicePanel key={selected.id} device={selected} onClose={() => setSelectedId(null)} />}
    </div>
  );
}
