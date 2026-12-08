import { useState } from "react";
import { useSession } from "../auth/SessionContext";
import { useHome } from "../home/HomeProvider";
import { useFavorites } from "../home/useFavorites";
import { primaryCapability } from "../home/deviceView";
import { DISPLAY_STATUS_LABEL } from "../home/labels";
import { DeviceCard } from "../components/DeviceCard";
import { DeviceDrawer } from "../components/DeviceDrawer";
import { StatusStrip } from "../components/StatusStrip";
import { ActivityFeed } from "../components/ActivityFeed";
import type { DeviceView } from "../api/types";

/** Devices that need a look: offline, or whose main reading is pending, stale or unknown. */
function needsAttention(device: DeviceView): boolean {
  if (device.connectivity === "offline") return true;
  const status = primaryCapability(device)?.status;
  return status === "pending" || status === "stale" || status === "unknown";
}

/** Daily-use screen: readings, pinned devices, what needs attention, rooms and recent activity. No 3D here. */
export function DashboardPage() {
  const { home, devices, role } = useHome();
  const { state } = useSession();
  const userId = state.status === "authenticated" ? state.session.user.id : "anonymous";
  const { favorites, toggle } = useFavorites(`${userId}.${home.id}`, devices);
  const [roomId, setRoomId] = useState<string | "all">("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const roomName = (id: string) => home.rooms.find((r) => r.id === id)?.name ?? "Chưa gán phòng";
  const selected = devices.find((d) => d.id === selectedId) ?? null;
  const pinned = favorites.map((id) => devices.find((d) => d.id === id)).filter((d): d is DeviceView => d !== undefined);
  const visible = roomId === "all" ? devices : devices.filter((d) => d.room_id === roomId);
  const attention = devices.filter(needsAttention);

  return (
    <div className={`dashboard${selected !== null ? " dashboard--drawer" : ""}`}>
      <StatusStrip />

      <div className="dashboard__grid">
        <section className="card" aria-labelledby="pinned-title">
          <div className="section-head">
            <h2 id="pinned-title">Thiết bị đã ghim</h2>
            <span className="muted small">{pinned.length} thiết bị</span>
          </div>
          {pinned.length === 0 ? (
            <p className="muted small">Ghim thiết bị bằng biểu tượng ghim trong danh sách bên dưới để xem ở đây.</p>
          ) : (
            <div className="device-grid">
              {pinned.map((device) => (
                <DeviceCard
                  key={device.id}
                  device={device}
                  roomName={roomName(device.room_id)}
                  selected={device.id === selectedId}
                  favorite
                  onOpen={setSelectedId}
                  onToggleFavorite={toggle}
                />
              ))}
            </div>
          )}
        </section>

        <section className="card" aria-labelledby="attention-title">
          <div className="section-head">
            <h2 id="attention-title">Cần chú ý</h2>
          </div>
          {attention.length === 0 ? (
            <p className="muted small">Không có thiết bị nào cần chú ý.</p>
          ) : (
            <ul className="attention">
              {attention.map((device) => {
                const status = device.connectivity === "offline" ? "offline" : (primaryCapability(device)?.status ?? "unknown");
                return (
                  <li key={device.id}>
                    <button type="button" className="attention__item" onClick={() => setSelectedId(device.id)}>
                      <span>{device.name}</span>
                      <span className="muted small">{roomName(device.room_id)}</span>
                      <span className={`badge badge--${status}`}>{DISPLAY_STATUS_LABEL[status]}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>

      <section className="card" aria-labelledby="devices-title">
        <div className="section-head section-head--wrap">
          <h2 id="devices-title">Tất cả thiết bị</h2>
          <div className="chips" role="group" aria-label="Lọc theo phòng">
            <button type="button" className="chip-button" aria-pressed={roomId === "all"} onClick={() => setRoomId("all")}>
              Tất cả
            </button>
            {home.rooms.map((room) => (
              <button
                key={room.id}
                type="button"
                className="chip-button"
                aria-pressed={roomId === room.id}
                onClick={() => setRoomId(room.id)}
              >
                {room.name}
              </button>
            ))}
          </div>
        </div>
        <div className="device-grid">
          {visible.map((device) => (
            <DeviceCard
              key={device.id}
              device={device}
              roomName={roomName(device.room_id)}
              selected={device.id === selectedId}
              favorite={favorites.includes(device.id)}
              onOpen={setSelectedId}
              onToggleFavorite={toggle}
            />
          ))}
        </div>
      </section>

      {role !== "guest" && <ActivityFeed limit={5} />}

      {selected !== null && (
        <DeviceDrawer key={selected.id} device={selected} roomName={roomName(selected.room_id)} onClose={() => setSelectedId(null)} />
      )}
    </div>
  );
}
