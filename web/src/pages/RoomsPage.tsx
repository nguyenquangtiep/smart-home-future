import { useState } from "react";
import { DeviceCard } from "../components/DeviceCard";
import { DevicePanel } from "../components/DevicePanel";
import { useHome } from "../home/HomeProvider";

export function RoomsPage() {
  const { home, devices } = useHome();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected = devices.find((d) => d.id === selectedId) ?? null;

  return (
    <div className="page page--split">
      <div className="rooms">
        {home.rooms.map((room) => {
          const inRoom = devices.filter((d) => d.room_id === room.id);
          return (
            <section key={room.id} className="card" aria-labelledby={`room-${room.id}`}>
              <h2 id={`room-${room.id}`}>
                {room.name} <span className="muted small">{inRoom.length} thiết bị</span>
              </h2>
              {inRoom.length === 0 ? (
                <p className="muted">Phòng chưa có thiết bị.</p>
              ) : (
                <div className="device-grid">
                  {inRoom.map((device) => (
                    <DeviceCard
                      key={device.id}
                      device={device}
                      selected={device.id === selectedId}
                      onSelect={setSelectedId}
                    />
                  ))}
                </div>
              )}
            </section>
          );
        })}
      </div>
      {selected !== null && <DevicePanel key={selected.id} device={selected} onClose={() => setSelectedId(null)} />}
    </div>
  );
}
