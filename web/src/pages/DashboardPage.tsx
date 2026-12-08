import { useState } from "react";
import { useSession } from "../auth/SessionContext";
import { useHome } from "../home/HomeProvider";
import { useFavorites } from "../home/useFavorites";
import { primaryCapability } from "../home/deviceView";
import { DISPLAY_STATUS_LABEL } from "../home/labels";
import { DeviceCard } from "../components/DeviceCard";
import { shortDeviceName } from "../home/deviceNames";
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

/** Daily-use screen: one summary line, warnings only when present, favourites, the other devices and recent activity. No 3D here. */
export function DashboardPage() {
  const { home, devices, role } = useHome();
  const { state } = useSession();
  const userId = state.status === "authenticated" ? state.session.user.id : "anonymous";
  const { favorites, toggle } = useFavorites(`${userId}.${home.id}`, devices);
  const [roomId, setRoomId] = useState<string | "all">("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const roomName = (id: string) => home.rooms.find((r) => r.id === id)?.name ?? "Chưa gán phòng";
  const selected = devices.find((d) => d.id === selectedId) ?? null;
  const pinned = favorites
    .map((id) => devices.find((d) => d.id === id))
    .filter((d): d is DeviceView => d !== undefined)
    .filter((d) => roomId === "all" || d.room_id === roomId);
  const inRoom = (device: DeviceView) => roomId === "all" || device.room_id === roomId;
  const visible = devices.filter(inRoom);
  const attention = devices.filter(needsAttention);

  const others = visible.filter((device) => !favorites.includes(device.id));
  // The other devices are grouped under their room, so the room name is written once, not on every card.
  const roomGroups = [
    ...home.rooms.map((room) => ({ key: room.id, name: room.name, devices: others.filter((d) => d.room_id === room.id) })),
    {
      key: "unassigned",
      name: "Chưa gán phòng",
      devices: others.filter((d) => !home.rooms.some((r) => r.id === d.room_id)),
    },
  ].filter((group) => group.devices.length > 0);
  const roomChips = (
    <div className="chips" role="group" aria-label="Lọc theo phòng">
      <button type="button" className="chip-button" aria-pressed={roomId === "all"} onClick={() => setRoomId("all")}>
        Tất cả
      </button>
      {home.rooms.map((room) => (
        <button key={room.id} type="button" className="chip-button" aria-pressed={roomId === room.id} onClick={() => setRoomId(room.id)}>
          {room.name}
        </button>
      ))}
    </div>
  );

  return (
    <div className={`dashboard${selected !== null ? " dashboard--drawer" : ""}`}>
      <StatusStrip />

      {attention.length > 0 && (
        <section className="alert-bar" aria-labelledby="attention-title">
          <h2 id="attention-title">Cần chú ý ({attention.length})</h2>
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
        </section>
      )}

      {roomChips}

      <section className="device-section" aria-labelledby="pinned-title">
        <div className="section-head">
          <h2 id="pinned-title">Yêu thích</h2>
        </div>
        {pinned.length === 0 ? (
          <p className="muted small">Bấm biểu tượng ngôi sao trên thẻ thiết bị để ghim thiết bị hay dùng vào đây.</p>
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

      <section className="device-section" aria-labelledby="devices-title">
        <div className="section-head">
          <h2 id="devices-title">Thiết bị khác</h2>
        </div>
        {roomGroups.length === 0 ? (
          <p className="muted small">Không còn thiết bị nào khác trong phòng này.</p>
        ) : (
          roomGroups.map((group) => (
            <div key={group.key} className="room-group">
              {/* With a room filter on, the chip above already names the room. */}
              {roomId === "all" && <h3 className="room-group__title">{group.name}</h3>}
              <div className="device-grid">
                {group.devices.map((device) => (
                  <DeviceCard
                    key={device.id}
                    device={device}
                    roomName={group.name}
                    displayName={shortDeviceName(device.name, group.name)}
                    showRoom={false}
                    selected={device.id === selectedId}
                    favorite={false}
                    onOpen={setSelectedId}
                    onToggleFavorite={toggle}
                  />
                ))}
              </div>
            </div>
          ))
        )}
      </section>

      {role !== "guest" && <ActivityFeed limit={5} />}

      {selected !== null && (
        <DeviceDrawer key={selected.id} device={selected} roomName={roomName(selected.room_id)} onClose={() => setSelectedId(null)} />
      )}
    </div>
  );
}
