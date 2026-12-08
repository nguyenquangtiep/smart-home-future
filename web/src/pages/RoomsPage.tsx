import { useState } from "react";
import { DeviceCard } from "../components/DeviceCard";
import { DeviceDrawer } from "../components/DeviceDrawer";
import { useHome } from "../home/HomeProvider";

/** Devices grouped by room. Opening one shows its controls in the drawer. */
export function RoomsPage() {
  const { home, devices } = useHome();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected = devices.find((d) => d.id === selectedId) ?? null;

  return (
    <div className={`rooms${selected !== null ? " rooms--drawer" : ""}`}>
      {home.rooms.map((room) => {
        const inRoom = devices.filter((d) => d.room_id === room.id);
        return (
          <section key={room.id} className="card" aria-labelledby={`room-${room.id}`}>
            <div className="section-head">
              <h2 id={`room-${room.id}`}>{room.name}</h2>
              <span className="muted small">{inRoom.length} thiết bị</span>
            </div>
            {inRoom.length === 0 ? (
              <p className="muted small">Phòng chưa có thiết bị.</p>
            ) : (
              <div className="device-grid">
                {inRoom.map((device) => (
                  <DeviceCard
                    key={device.id}
                    device={device}
                    roomName={room.name}
                    selected={device.id === selectedId}
                    onOpen={setSelectedId}
                  />
                ))}
              </div>
            )}
          </section>
        );
      })}
      {selected !== null && (
        <DeviceDrawer
          key={selected.id}
          device={selected}
          roomName={home.rooms.find((r) => r.id === selected.room_id)?.name ?? "Chưa gán phòng"}
          onClose={() => setSelectedId(null)}
        />
      )}
    </div>
  );
}
