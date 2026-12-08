import type { DeviceView, HomeSummary } from "../api/types";
import { houseBounds } from "../twin/cameraViews";
import { DISPLAY_STATUS_LABEL } from "../home/labels";
import { primaryCapability, capabilityText } from "../home/deviceView";
import { isLitLight } from "../twin/deviceVisual";

interface Props {
  home: HomeSummary;
  devices: DeviceView[];
  selectedId: string | null;
  onSelect: (deviceId: string) => void;
  onFocusRoom: (roomId: string) => void;
}

const PADDING_M = 0.8;

/** Plain floor plan: the full-function alternative to the 3D model. Same data, same actions. */
export function FloorPlan2D({ home, devices, selectedId, onSelect, onFocusRoom }: Props) {
  const footprints = home.rooms.map((r) => r.footprint);
  const bounds = houseBounds(footprints);
  const width = bounds.maxX - bounds.minX + 2 * PADDING_M;
  const depth = bounds.maxZ - bounds.minZ + 2 * PADDING_M;
  const left = (x: number) => ((x - bounds.minX + PADDING_M) / width) * 100;
  const top = (z: number) => ((z - bounds.minZ + PADDING_M) / depth) * 100;

  const placed = devices.filter((d) => d.placement !== null);

  return (
    <div className="plan-wrap">
    <div className="plan" style={{ aspectRatio: `${width} / ${depth}` }}>
      {home.rooms.map((room) => {
        const [x, z, w, d] = room.footprint;
        return (
          <button
            key={room.id}
            type="button"
            className="plan__room"
            style={{ left: `${left(x)}%`, top: `${top(z)}%`, width: `${(w / width) * 100}%`, height: `${(d / depth) * 100}%` }}
            onClick={() => onFocusRoom(room.id)}
          >
            <span>{room.name}</span>
          </button>
        );
      })}
      {placed.map((device) => {
          const [x, , z] = device.placement?.position ?? [0, 0, 0];
          const status = device.connectivity === "offline" ? "offline" : (primaryCapability(device)?.status ?? "unknown");
          const main = primaryCapability(device);
          const label = `${device.name}: ${main !== undefined ? capabilityText(main) : "Chưa có số liệu"}, ${DISPLAY_STATUS_LABEL[status]}`;
          return (
            <button
              key={device.id}
              type="button"
              className={`plan__device plan__device--${status}${isLitLight(device) ? " plan__device--lit" : ""}${device.id === selectedId ? " plan__device--selected" : ""}`}
              style={{ left: `${left(x)}%`, top: `${top(z)}%` }}
              aria-label={label}
              aria-pressed={device.id === selectedId}
              title={label}
              onClick={() => onSelect(device.id)}
            />
          );
        })}
    </div>
    <ul className="plan__list" aria-label="Danh sách thiết bị trên sơ đồ">
      {placed.map((device) => {
        const main = primaryCapability(device);
        const status = device.connectivity === "offline" ? "offline" : (main?.status ?? "unknown");
        return (
          <li key={device.id}>
            <button
              type="button"
              className={`plan__list-item${device.id === selectedId ? " plan__list-item--selected" : ""}`}
              aria-pressed={device.id === selectedId}
              onClick={() => onSelect(device.id)}
            >
              <span className="plan__list-name">{device.name}</span>
              <span className="plan__list-value">{main !== undefined ? capabilityText(main) : "Chưa có số liệu"}</span>
              <span className={`badge badge--${status}`}>{DISPLAY_STATUS_LABEL[status]}</span>
            </button>
          </li>
        );
      })}
    </ul>
    </div>
  );
}
