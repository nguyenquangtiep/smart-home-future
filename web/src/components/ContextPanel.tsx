import type { DeviceView, HomeSummary } from "../api/types";

type RoomView = HomeSummary["rooms"][number];
import { useHome } from "../home/HomeProvider";
import { DevicePanel } from "./DevicePanel";
import { DeviceCard } from "./DeviceCard";
import { QuickControls } from "./QuickControls";

interface Props {
  selected: DeviceView | null;
  room: RoomView | null;
  onSelect: (deviceId: string) => void;
  onClearSelection: () => void;
  onClearRoom: () => void;
}

/** Right-hand context: the chosen device's controls, else the chosen room, else one-tap home controls. */
export function ContextPanel({ selected, room, onSelect, onClearSelection, onClearRoom }: Props) {
  const { devices } = useHome();
  if (selected !== null) {
    return <DevicePanel key={selected.id} device={selected} onClose={onClearSelection} />;
  }

  if (room !== null) {
    const inRoom = devices.filter((d) => d.room_id === room.id);
    return (
      <section className="card context" aria-labelledby="context-title">
        <div className="section-head">
          <h2 id="context-title">{room.name}</h2>
          <button type="button" className="link-button" onClick={onClearRoom}>
            Toàn nhà
          </button>
        </div>
        {inRoom.length === 0 ? (
          <p className="muted">Phòng chưa có thiết bị.</p>
        ) : (
          <div className="context__devices">
            {inRoom.map((device) => (
              <DeviceCard key={device.id} device={device} selected={false} onSelect={onSelect} />
            ))}
          </div>
        )}
      </section>
    );
  }

  const controls = devices.flatMap((device) => {
    const capability = device.capabilities.find((c) => c.kind === "on_off");
    return capability === undefined ? [] : [{ device, capability }];
  });
  return (
    <section className="card context" aria-labelledby="context-title">
      <div className="section-head">
        <h2 id="context-title">Điều khiển nhanh</h2>
      </div>
      <p className="muted small">Chọn một thiết bị trên mô hình để xem chi tiết. Đèn và ổ cắm bật tắt ngay tại đây.</p>
      <QuickControls controls={controls} />
    </section>
  );
}
