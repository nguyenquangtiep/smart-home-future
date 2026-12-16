import type { AttentionItem } from "../home/attention";
import { DISPLAY_STATUS_LABEL, formatValue } from "../home/labels";

/**
 * The dashboard's "Cần chú ý" list. Each row opens the device's existing drawer, where the standard controls and their
 * permission checks apply: an unlocked lock is locked from there, never from a second control here.
 */
export function AttentionList({
  items,
  roomName,
  onOpen,
}: {
  items: AttentionItem[];
  roomName: (roomId: string) => string;
  onOpen: (deviceId: string) => void;
}) {
  if (items.length === 0) return null;
  return (
    <section className="alert-bar" aria-labelledby="attention-title">
      <h2 id="attention-title">Cần chú ý ({items.length})</h2>
      <ul className="attention">
        {items.map((item) => {
          const { device } = item;
          if (item.reason === "unlocked") {
            // A simulated report is marked as such, so it never reads as a real door state.
            const state = formatValue("lock", "unlocked");
            const label = item.status === "simulated" ? `${state} · ${DISPLAY_STATUS_LABEL.simulated}` : state;
            return (
              <li key={device.id}>
                <button type="button" className="attention__item attention__item--unlocked" onClick={() => onOpen(device.id)}>
                  <span>{device.name}</span>
                  <span className="muted small">{roomName(device.room_id)}</span>
                  <span className="badge badge--unlocked">{label}</span>
                  <span className="visually-hidden">. Mở chi tiết để khóa.</span>
                </button>
              </li>
            );
          }
          return (
            <li key={device.id}>
              <button type="button" className="attention__item" onClick={() => onOpen(device.id)}>
                <span>{device.name}</span>
                <span className="muted small">{roomName(device.room_id)}</span>
                <span className={`badge badge--${item.reason}`}>{DISPLAY_STATUS_LABEL[item.reason]}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
